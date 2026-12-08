"""FastAPI backend serving the ID Photo Grid API and frontend."""

from __future__ import annotations

from dataclasses import asdict
import io
from pathlib import Path
import re

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError

from backend.portrait import (
    AIConfigError,
    AIUpstreamError,
    CropRect,
    ToneAdjustments,
    ai_detection_available,
    ai_edit_portrait_bytes,
    analyze_portrait_bytes,
    apply_tone_adjustments,
    list_ai_edit_options_payload,
    list_standards_payload,
    standardize_portrait_bytes,
)
from id_photo_grid import (
    PAPER_PRESETS,
    PHOTO_PRESETS,
    compute_grid_layout,
    encode_image,
    generate_grid,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB

app = FastAPI(
    title="ID Photo Grid API",
    version="1.0.0",
    description="Generate print-ready ID/passport photo grids at custom DPI.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "Content-Disposition",
        "X-Grid-Cols",
        "X-Grid-Rows",
        "X-Grid-Total",
        "X-Image-Width",
        "X-Image-Height",
        "X-Photo-Width",
        "X-Photo-Height",
        "X-Image-DPI",
        "X-Standard",
        "X-Head-Ratio",
        "X-Rotation-Deg",
        "X-Padded",
        "X-Detection-Method",
        "X-AI-Model",
    ],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def _sanitize_token(value: str | None, fallback: str = "id_photo") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (value or "").strip())
    cleaned = cleaned.strip("._")
    return cleaned or fallback


def _sanitize_stem(filename: str | None) -> str:
    stem = Path(filename or "id_photo").stem
    return _sanitize_token(stem, fallback="id_photo")


def _parse_optional_crop(
    crop_x: float | None,
    crop_y: float | None,
    crop_w: float | None,
    crop_h: float | None,
) -> CropRect | None:
    vals = (crop_x, crop_y, crop_w, crop_h)
    if all(v is None for v in vals):
        return None
    if any(v is None for v in vals):
        raise HTTPException(
            status_code=400,
            detail="All of crop_x, crop_y, crop_w, and crop_h must be provided together.",
        )
    assert crop_x is not None and crop_y is not None and crop_w is not None and crop_h is not None
    if crop_w <= 0 or crop_h <= 0:
        raise HTTPException(status_code=400, detail="crop_w and crop_h must be positive.")
    return CropRect(x=crop_x, y=crop_y, w=crop_w, h=crop_h)


async def _read_validated_upload(file: UploadFile) -> bytes:
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 25 MB limit.")
    return raw_bytes


def _render_single_and_encode(
    raw_bytes: bytes,
    photo: str,
    dpi: int,
    fmt: str,
    quality: int,
    no_subsampling: bool,
    png_compress: int,
    standard: str,
    head_ratio: float | None,
    crop: CropRect | None,
    rotation_deg: float | None,
    pad_color: str,
    tone: ToneAdjustments | None = None,
) -> tuple[bytes, str, str, dict[str, str]]:
    try:
        result = standardize_portrait_bytes(
            raw_bytes=raw_bytes,
            photo_raw=photo,
            dpi=dpi,
            standard=standard,
            head_ratio=head_ratio,
            crop=crop,
            rotation_deg=rotation_deg,
            pad_color=pad_color,
            tone=tone,
        )
        data, media_type, ext = encode_image(
            canvas=result.image,
            fmt=fmt,
            dpi=dpi,
            quality=quality,
            no_subsampling=no_subsampling,
            png_compress=png_compress,
        )
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image file.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    meta = {
        "photo_width": str(result.photo_width_px),
        "photo_height": str(result.photo_height_px),
        "dpi": str(dpi),
        "standard": result.standard,
        "head_ratio": f"{result.head_ratio:.4f}",
        "rotation_deg": f"{result.rotation_deg:.2f}",
        "padded": "true" if result.padded else "false",
        "detection_method": result.detection_method,
    }
    return data, media_type, ext, meta


def _render_and_encode(
    raw_bytes: bytes,
    sheet: str,
    photo: str,
    dpi: int,
    fmt: str,
    quality: int,
    no_subsampling: bool,
    png_compress: int,
    gap_mm: float,
    min_margin_mm: float,
    no_guides: bool,
    auto_standardize: bool = False,
    standard: str = "passport_icao",
    head_ratio: float | None = None,
    crop: CropRect | None = None,
    rotation_deg: float | None = None,
    pad_color: str = "auto",
    tone: ToneAdjustments | None = None,
) -> tuple[bytes, str, str, dict[str, str]]:
    try:
        std_meta: dict[str, str] = {}
        if crop is not None or auto_standardize:
            standardized = standardize_portrait_bytes(
                raw_bytes=raw_bytes,
                photo_raw=photo,
                dpi=dpi,
                standard=standard,
                head_ratio=head_ratio,
                crop=crop,
                rotation_deg=rotation_deg,
                pad_color=pad_color,
                tone=tone,
            )
            source: io.BytesIO | Image.Image = standardized.image
            std_meta = {
                "standard": standardized.standard,
                "head_ratio": f"{standardized.head_ratio:.4f}",
                "rotation_deg": f"{standardized.rotation_deg:.2f}",
                "padded": "true" if standardized.padded else "false",
            }
        elif tone is not None and not tone.is_identity():
            with Image.open(io.BytesIO(raw_bytes)) as raw_img:
                oriented = ImageOps.exif_transpose(raw_img).convert("RGB")
            source = apply_tone_adjustments(oriented, tone)
        else:
            source = io.BytesIO(raw_bytes)

        result = generate_grid(
            source=source,
            sheet_raw=sheet,
            photo_raw=photo,
            dpi=dpi,
            gap_mm=gap_mm,
            margin_min_mm=min_margin_mm,
            draw_guides=not no_guides,
        )
        data, media_type, ext = encode_image(
            canvas=result.image,
            fmt=fmt,
            dpi=dpi,
            quality=quality,
            no_subsampling=no_subsampling,
            png_compress=png_compress,
        )
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image file.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    layout = result.layout
    meta = {
        "cols": str(layout.cols),
        "rows": str(layout.rows),
        "total": str(layout.total_photos),
        "sheet_width": str(layout.sheet_width_px),
        "sheet_height": str(layout.sheet_height_px),
        "photo_width": str(layout.photo_width_px),
        "photo_height": str(layout.photo_height_px),
        "dpi": str(layout.dpi),
        **std_meta,
    }
    return data, media_type, ext, meta


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found.")
    return FileResponse(index_path)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/presets")
def get_presets() -> dict[str, object]:
    sheets = [
        {
            "id": key,
            "label": key.upper() if key in {"a4", "a5"} else key,
            "width": vals[0],
            "height": vals[1],
            "unit": vals[2],
        }
        for key, vals in PAPER_PRESETS.items()
    ]
    photos = [
        {
            "id": key,
            "label": key,
            "width": vals[0],
            "height": vals[1],
            "unit": vals[2],
        }
        for key, vals in PHOTO_PRESETS.items()
    ]
    quick_presets = [
        {"id": "vn_4x6_on_4x6in", "label": "4×6 cm · 4×6 in", "sheet": "4x6in", "photo": "4x6cm"},
        {"id": "vn_3x4_on_5x7in", "label": "3×4 cm · 5×7 in", "sheet": "5x7in", "photo": "3x4cm"},
        {"id": "intl_35x45_on_4x6in", "label": "3.5×4.5 cm · 4×6 in", "sheet": "4x6in", "photo": "3.5x4.5cm"},
        {"id": "us_2x2_on_4x6in", "label": "2×2 in · 4×6 in", "sheet": "4x6in", "photo": "2x2in"},
        {"id": "vn_4x6_on_a4", "label": "4×6 cm · A4", "sheet": "a4", "photo": "4x6cm"},
    ]
    defaults = {
        "sheet": "4x6in",
        "photo": "4x6cm",
        "dpi": 600,
        "format": "jpg",
        "quality": 100,
        "no_subsampling": True,
        "png_compress": 6,
        "gap_mm": 1.7,
        "min_margin_mm": 3.0,
        "no_guides": False,
    }
    return {
        "sheets": sheets,
        "photos": photos,
        "quick_presets": quick_presets,
        "standards": list_standards_payload(),
        "ai_available": ai_detection_available(),
        "ai_edit_options": list_ai_edit_options_payload(),
        "defaults": defaults,
    }


@app.get("/api/standards")
def get_standards() -> dict[str, object]:
    return {
        "standards": list_standards_payload(),
        "ai_available": ai_detection_available(),
        "ai_edit_options": list_ai_edit_options_payload(),
    }


def _run_ai_edit(
    raw_bytes: bytes,
    bg_mode: str,
    bg_color: str | None,
    clothing_preset: str,
    clothing_prompt: str,
    studio_lighting: bool,
    extra_instructions: str,
    crop_hint: CropRect | None,
) -> tuple[bytes, str, dict[str, str]]:
    try:
        return ai_edit_portrait_bytes(
            raw_bytes=raw_bytes,
            bg_mode=bg_mode,
            bg_color=bg_color,
            clothing_preset=clothing_preset,
            clothing_prompt=clothing_prompt,
            studio_lighting=studio_lighting,
            extra_instructions=extra_instructions,
            crop_hint=crop_hint,
        )
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image file.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/portrait/ai-edit")
async def ai_edit_portrait(
    file: UploadFile = File(...),
    bg_mode: str = Form("keep"),
    bg_color: str | None = Form(None),
    clothing_preset: str = Form("keep"),
    clothing_prompt: str = Form(""),
    studio_lighting: bool = Form(False),
    extra_instructions: str = Form(""),
    crop_x: float | None = Form(None),
    crop_y: float | None = Form(None),
    crop_w: float | None = Form(None),
    crop_h: float | None = Form(None),
) -> Response:
    crop_hint = _parse_optional_crop(crop_x, crop_y, crop_w, crop_h)
    raw_bytes = await _read_validated_upload(file)
    data, media_type, meta = await run_in_threadpool(
        _run_ai_edit,
        raw_bytes,
        bg_mode,
        bg_color,
        clothing_preset,
        clothing_prompt,
        studio_lighting,
        extra_instructions,
        crop_hint,
    )
    stem = _sanitize_stem(file.filename)
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{stem}_ai_studio.jpg"',
            "X-Image-Width": meta["width"],
            "X-Image-Height": meta["height"],
            "X-AI-Model": meta["model"],
        },
    )


@app.post("/api/portrait/analyze")
async def analyze_portrait(
    file: UploadFile = File(...),
    photo: str = Form("4x6cm"),
    standard: str = Form("passport_icao"),
    head_ratio: float | None = Form(None, ge=0.35, le=0.85),
) -> dict[str, object]:
    raw_bytes = await _read_validated_upload(file)
    try:
        analysis = await run_in_threadpool(
            analyze_portrait_bytes,
            raw_bytes,
            photo,
            standard,
            head_ratio,
        )
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image file.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return analysis.to_dict()


@app.post("/api/portrait/standardize")
async def standardize_portrait(
    file: UploadFile = File(...),
    photo: str = Form("4x6cm"),
    dpi: int = Form(600, ge=72, le=1200),
    format: str = Form("jpg"),
    quality: int = Form(100, ge=1, le=100),
    no_subsampling: bool = Form(True),
    png_compress: int = Form(6, ge=0, le=9),
    standard: str = Form("passport_icao"),
    head_ratio: float | None = Form(None, ge=0.35, le=0.85),
    crop_x: float | None = Form(None),
    crop_y: float | None = Form(None),
    crop_w: float | None = Form(None),
    crop_h: float | None = Form(None),
    rotation_deg: float | None = Form(None, ge=-45.0, le=45.0),
    pad_color: str = Form("auto"),
    brightness: float = Form(1.0, ge=0.5, le=1.6),
    contrast: float = Form(1.0, ge=0.5, le=1.6),
    saturation: float = Form(1.0, ge=0.5, le=1.6),
    sharpness: float = Form(1.0, ge=0.5, le=2.0),
    warmth: float = Form(0.0, ge=-30.0, le=30.0),
    shadow_lift: float = Form(1.0, ge=0.7, le=1.4),
) -> Response:
    crop = _parse_optional_crop(crop_x, crop_y, crop_w, crop_h)
    raw_bytes = await _read_validated_upload(file)
    tone = ToneAdjustments(
        brightness=brightness,
        contrast=contrast,
        saturation=saturation,
        sharpness=sharpness,
        warmth=warmth,
        shadow_lift=shadow_lift,
    )

    data, media_type, ext, meta = await run_in_threadpool(
        _render_single_and_encode,
        raw_bytes,
        photo,
        dpi,
        format,
        quality,
        no_subsampling,
        png_compress,
        standard,
        head_ratio,
        crop,
        rotation_deg,
        pad_color,
        tone,
    )

    stem = _sanitize_stem(file.filename)
    photo_tag = _sanitize_token(photo, "photo")
    std_tag = _sanitize_token(standard, "standard")
    download_name = f"{stem}_{std_tag}_{photo_tag}_{dpi}dpi.{ext}"

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{download_name}"',
            "X-Photo-Width": meta["photo_width"],
            "X-Photo-Height": meta["photo_height"],
            "X-Image-DPI": meta["dpi"],
            "X-Standard": meta["standard"],
            "X-Head-Ratio": meta["head_ratio"],
            "X-Rotation-Deg": meta["rotation_deg"],
            "X-Padded": meta["padded"],
            "X-Detection-Method": meta["detection_method"],
        },
    )


@app.get("/api/layout")
def get_layout(
    sheet: str = Query("4x6in"),
    photo: str = Query("4x6cm"),
    dpi: int = Query(600, ge=72, le=1200),
    gap_mm: float = Query(1.7, ge=0.0, le=50.0),
    min_margin_mm: float = Query(3.0, ge=0.0, le=100.0),
) -> dict[str, int]:
    try:
        layout = compute_grid_layout(
            sheet_raw=sheet,
            photo_raw=photo,
            dpi=dpi,
            gap_mm=gap_mm,
            margin_min_mm=min_margin_mm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return asdict(layout)


@app.post("/api/grid")
async def create_grid(
    file: UploadFile = File(...),
    sheet: str = Form("4x6in"),
    photo: str = Form("4x6cm"),
    dpi: int = Form(600, ge=72, le=1200),
    format: str = Form("jpg"),
    quality: int = Form(100, ge=1, le=100),
    no_subsampling: bool = Form(False),
    png_compress: int = Form(6, ge=0, le=9),
    gap_mm: float = Form(1.7, ge=0.0, le=50.0),
    min_margin_mm: float = Form(3.0, ge=0.0, le=100.0),
    no_guides: bool = Form(False),
    auto_standardize: bool = Form(False),
    standard: str = Form("passport_icao"),
    head_ratio: float | None = Form(None, ge=0.35, le=0.85),
    crop_x: float | None = Form(None),
    crop_y: float | None = Form(None),
    crop_w: float | None = Form(None),
    crop_h: float | None = Form(None),
    rotation_deg: float | None = Form(None, ge=-45.0, le=45.0),
    pad_color: str = Form("auto"),
    brightness: float = Form(1.0, ge=0.5, le=1.6),
    contrast: float = Form(1.0, ge=0.5, le=1.6),
    saturation: float = Form(1.0, ge=0.5, le=1.6),
    sharpness: float = Form(1.0, ge=0.5, le=2.0),
    warmth: float = Form(0.0, ge=-30.0, le=30.0),
    shadow_lift: float = Form(1.0, ge=0.7, le=1.4),
) -> Response:
    crop = _parse_optional_crop(crop_x, crop_y, crop_w, crop_h)
    raw_bytes = await _read_validated_upload(file)
    tone = ToneAdjustments(
        brightness=brightness,
        contrast=contrast,
        saturation=saturation,
        sharpness=sharpness,
        warmth=warmth,
        shadow_lift=shadow_lift,
    )

    data, media_type, ext, meta = await run_in_threadpool(
        _render_and_encode,
        raw_bytes,
        sheet,
        photo,
        dpi,
        format,
        quality,
        no_subsampling,
        png_compress,
        gap_mm,
        min_margin_mm,
        no_guides,
        auto_standardize,
        standard,
        head_ratio,
        crop,
        rotation_deg,
        pad_color,
        tone,
    )

    stem = _sanitize_stem(file.filename)
    photo_tag = _sanitize_token(photo, "photo")
    sheet_tag = _sanitize_token(sheet, "sheet")
    download_name = f"{stem}_{photo_tag}_on_{sheet_tag}_{dpi}dpi.{ext}"

    headers = {
        "Content-Disposition": f'inline; filename="{download_name}"',
        "X-Grid-Cols": meta["cols"],
        "X-Grid-Rows": meta["rows"],
        "X-Grid-Total": meta["total"],
        "X-Image-Width": meta["sheet_width"],
        "X-Image-Height": meta["sheet_height"],
        "X-Photo-Width": meta["photo_width"],
        "X-Photo-Height": meta["photo_height"],
        "X-Image-DPI": meta["dpi"],
    }
    if "standard" in meta:
        headers["X-Standard"] = meta["standard"]
        headers["X-Head-Ratio"] = meta["head_ratio"]
        headers["X-Rotation-Deg"] = meta["rotation_deg"]
        headers["X-Padded"] = meta["padded"]

    return Response(
        content=data,
        media_type=media_type,
        headers=headers,
    )
