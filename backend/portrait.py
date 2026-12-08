"""Portrait face detection, geometric standardization, and high-res framing."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import io
import json
import math
import os
import re
from statistics import median
from typing import Any
import urllib.error
import urllib.request

from PIL import Image, ImageEnhance, ImageOps

from id_photo_grid import center_crop_to_aspect, parse_dimension_pair, to_pixels

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_GEMINI_IMAGE_MODEL = "gemini-3.1-flash-image"

BACKGROUND_PRESETS: dict[str, dict[str, str | None]] = {
    "keep": {"id": "keep", "label": "Keep Original", "color": None},
    "white": {"id": "white", "label": "Pure White", "color": "#ffffff"},
    "light_gray": {"id": "light_gray", "label": "Light Gray", "color": "#e5e7eb"},
    "id_blue": {"id": "id_blue", "label": "ID Blue", "color": "#2e86de"},
    "light_blue": {"id": "light_blue", "label": "Light Blue", "color": "#d9ecff"},
    "red": {"id": "red", "label": "Visa Red", "color": "#c62828"},
}

CLOTHING_PRESETS: dict[str, dict[str, str]] = {
    "keep": {"id": "keep", "label": "Keep Original Clothes", "prompt": ""},
    "white_shirt": {
        "id": "white_shirt",
        "label": "White Collared Shirt",
        "prompt": "a crisp, neatly pressed white collared button-up dress shirt",
    },
    "light_blue_shirt": {
        "id": "light_blue_shirt",
        "label": "Light Blue Dress Shirt",
        "prompt": "a neat light blue collared button-up dress shirt",
    },
    "dark_suit_white_shirt": {
        "id": "dark_suit_white_shirt",
        "label": "Dark Suit & White Shirt",
        "prompt": "a well-fitted dark navy suit jacket over a crisp white collared shirt",
    },
    "dark_suit_tie": {
        "id": "dark_suit_tie",
        "label": "Dark Suit, White Shirt & Tie",
        "prompt": "a formal dark charcoal suit jacket, crisp white collared dress shirt, and dark navy necktie",
    },
    "smart_blazer": {
        "id": "smart_blazer",
        "label": "Smart Casual Blazer",
        "prompt": "a neat dark tailored blazer over a clean crew-neck shirt",
    },
    "custom": {"id": "custom", "label": "Custom Outfit…", "prompt": ""},
}


class AIConfigError(RuntimeError):
    """Raised when required AI credentials/configuration are missing."""


class AIUpstreamError(RuntimeError):
    """Raised when an upstream Gemini image editing request fails."""

NAMED_PAD_COLORS: dict[str, tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "light_gray": (241, 245, 249),
    "gray": (241, 245, 249),
    "blue": (217, 236, 255),
    "id_blue": (59, 130, 246),
}


@dataclass(frozen=True)
class PortraitStandard:
    id: str
    label: str
    description: str
    recommended_photo: str | None
    head_ratio_default: float
    head_ratio_min: float
    head_ratio_max: float
    top_margin_ratio: float
    eye_from_top_ratio: float
    default_pad_color: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "recommended_photo": self.recommended_photo,
            "head_ratio_default": self.head_ratio_default,
            "head_ratio_min": self.head_ratio_min,
            "head_ratio_max": self.head_ratio_max,
            "top_margin_ratio": self.top_margin_ratio,
            "eye_from_top_ratio": self.eye_from_top_ratio,
            "default_pad_color": self.default_pad_color,
        }


PORTRAIT_STANDARDS: dict[str, PortraitStandard] = {
    "passport_icao": PortraitStandard(
        id="passport_icao",
        label="Passport / ID (70–75%)",
        description="ICAO / EU / Vietnam style framing where head occupies 70–75% of photo height.",
        recommended_photo="3.5x4.5cm",
        head_ratio_default=0.725,
        head_ratio_min=0.70,
        head_ratio_max=0.75,
        top_margin_ratio=0.11,
        eye_from_top_ratio=0.40,
        default_pad_color="#ffffff",
    ),
    "vn_4x6": PortraitStandard(
        id="vn_4x6",
        label="ID 4×6 / 3×4 cm (70–75%)",
        description="Standard 4×6 cm or 3×4 cm ID card framing with 70–75% head height.",
        recommended_photo="4x6cm",
        head_ratio_default=0.725,
        head_ratio_min=0.70,
        head_ratio_max=0.75,
        top_margin_ratio=0.11,
        eye_from_top_ratio=0.40,
        default_pad_color="#ffffff",
    ),
    "us_passport": PortraitStandard(
        id="us_passport",
        label="US Passport 2×2 in (50–69%)",
        description="US Department of State 2×2 in square framing (head 50–69% of height).",
        recommended_photo="2x2in",
        head_ratio_default=0.60,
        head_ratio_min=0.50,
        head_ratio_max=0.69,
        top_margin_ratio=0.13,
        eye_from_top_ratio=0.38,
        default_pad_color="#ffffff",
    ),
    "profile": PortraitStandard(
        id="profile",
        label="Profile / Avatar (50–60%)",
        description="Balanced head-and-shoulders framing for professional profiles and badges.",
        recommended_photo="2x2in",
        head_ratio_default=0.55,
        head_ratio_min=0.45,
        head_ratio_max=0.62,
        top_margin_ratio=0.14,
        eye_from_top_ratio=0.36,
        default_pad_color="#f8fafc",
    ),
    "custom": PortraitStandard(
        id="custom",
        label="Custom Framing",
        description="Free head-height ratio adjustment for custom photo specs.",
        recommended_photo=None,
        head_ratio_default=0.725,
        head_ratio_min=0.35,
        head_ratio_max=0.85,
        top_margin_ratio=0.11,
        eye_from_top_ratio=0.40,
        default_pad_color="#ffffff",
    ),
}


@dataclass(frozen=True)
class NormalizedBox:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    def to_dict(self) -> dict[str, float]:
        return {
            "x1": round(self.x1, 5),
            "y1": round(self.y1, 5),
            "x2": round(self.x2, 5),
            "y2": round(self.y2, 5),
        }


@dataclass(frozen=True)
class NormalizedPoint:
    x: float
    y: float

    def to_dict(self) -> dict[str, float]:
        return {"x": round(self.x, 5), "y": round(self.y, 5)}


@dataclass(frozen=True)
class CropRect:
    x: float
    y: float
    w: float
    h: float

    def to_dict(self) -> dict[str, float]:
        return {
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "w": round(self.w, 6),
            "h": round(self.h, 6),
        }


@dataclass(frozen=True)
class ToneAdjustments:
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    sharpness: float = 1.0
    warmth: float = 0.0
    shadow_lift: float = 1.0

    def is_identity(self) -> bool:
        return (
            abs(self.brightness - 1.0) <= 1e-3
            and abs(self.contrast - 1.0) <= 1e-3
            and abs(self.saturation - 1.0) <= 1e-3
            and abs(self.sharpness - 1.0) <= 1e-3
            and abs(self.warmth) <= 1e-2
            and abs(self.shadow_lift - 1.0) <= 1e-3
        )

    def clamped(self) -> ToneAdjustments:
        return ToneAdjustments(
            brightness=max(0.5, min(1.6, float(self.brightness))),
            contrast=max(0.5, min(1.6, float(self.contrast))),
            saturation=max(0.5, min(1.6, float(self.saturation))),
            sharpness=max(0.5, min(2.0, float(self.sharpness))),
            warmth=max(-30.0, min(30.0, float(self.warmth))),
            shadow_lift=max(0.7, min(1.4, float(self.shadow_lift))),
        )

    def to_dict(self) -> dict[str, float]:
        return {
            "brightness": round(self.brightness, 3),
            "contrast": round(self.contrast, 3),
            "saturation": round(self.saturation, 3),
            "sharpness": round(self.sharpness, 3),
            "warmth": round(self.warmth, 1),
            "shadow_lift": round(self.shadow_lift, 3),
        }


@dataclass(frozen=True)
class PortraitDetection:
    face_count: int
    head_box: NormalizedBox
    left_eye: NormalizedPoint
    right_eye: NormalizedPoint
    method: str
    warnings: tuple[str, ...] = ()
    recommended_tone: ToneAdjustments = ToneAdjustments()
    lighting_note: str = ""


@dataclass(frozen=True)
class PortraitAnalysis:
    image_width: int
    image_height: int
    standard: str
    target_head_ratio: float
    actual_head_ratio: float
    eye_line_ratio: float
    rotation_deg: float
    needs_padding: bool
    detection_method: str
    face_count: int
    head_box: NormalizedBox
    left_eye: NormalizedPoint
    right_eye: NormalizedPoint
    suggested_crop: CropRect
    checks: dict[str, bool]
    warnings: tuple[str, ...]
    recommended_tone: ToneAdjustments = ToneAdjustments()
    lighting_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "image_width": self.image_width,
            "image_height": self.image_height,
            "standard": self.standard,
            "target_head_ratio": round(self.target_head_ratio, 4),
            "actual_head_ratio": round(self.actual_head_ratio, 4),
            "eye_line_ratio": round(self.eye_line_ratio, 4),
            "rotation_deg": round(self.rotation_deg, 2),
            "needs_padding": self.needs_padding,
            "detection_method": self.detection_method,
            "face_count": self.face_count,
            "head_box": self.head_box.to_dict(),
            "left_eye": self.left_eye.to_dict(),
            "right_eye": self.right_eye.to_dict(),
            "suggested_crop": self.suggested_crop.to_dict(),
            "checks": self.checks,
            "warnings": list(self.warnings),
            "recommended_adjustments": self.recommended_tone.to_dict(),
            "lighting_note": self.lighting_note,
        }


@dataclass(frozen=True)
class StandardizeResult:
    image: Image.Image
    photo_width_px: int
    photo_height_px: int
    standard: str
    head_ratio: float
    rotation_deg: float
    padded: bool
    detection_method: str
    crop: CropRect


def ai_detection_available() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def list_standards_payload() -> list[dict[str, Any]]:
    return [std.to_dict() for std in PORTRAIT_STANDARDS.values()]


def list_ai_edit_options_payload() -> dict[str, Any]:
    image_model = os.environ.get("GEMINI_IMAGE_MODEL", DEFAULT_GEMINI_IMAGE_MODEL).strip() or DEFAULT_GEMINI_IMAGE_MODEL
    return {
        "backgrounds": list(BACKGROUND_PRESETS.values()),
        "clothing_presets": list(CLOTHING_PRESETS.values()),
        "ai_edit_available": ai_detection_available(),
        "image_model": image_model,
    }


def apply_tone_adjustments(img: Image.Image, tone: ToneAdjustments) -> Image.Image:
    """Apply deterministic brightness, contrast, shadow lift, warmth, saturation, and sharpness."""
    t = tone.clamped()
    if t.is_identity():
        return img

    work = img.convert("RGB")
    if abs(t.shadow_lift - 1.0) > 1e-3:
        gamma = 1.0 / t.shadow_lift
        lut = [max(0, min(255, int(round(255.0 * ((i / 255.0) ** gamma))))) for i in range(256)]
        work = work.point(lut * 3)

    if abs(t.brightness - 1.0) > 1e-3:
        work = ImageEnhance.Brightness(work).enhance(t.brightness)
    if abs(t.contrast - 1.0) > 1e-3:
        work = ImageEnhance.Contrast(work).enhance(t.contrast)
    if abs(t.saturation - 1.0) > 1e-3:
        work = ImageEnhance.Color(work).enhance(t.saturation)
    if abs(t.sharpness - 1.0) > 1e-3:
        work = ImageEnhance.Sharpness(work).enhance(t.sharpness)

    if abs(t.warmth) > 1e-2:
        w = t.warmth
        r_lut = [max(0, min(255, int(round(i + 1.1 * w)))) for i in range(256)]
        g_lut = [max(0, min(255, int(round(i + 0.15 * w)))) for i in range(256)]
        b_lut = [max(0, min(255, int(round(i - 1.1 * w)))) for i in range(256)]
        work = work.point(r_lut + g_lut + b_lut)

    return work


def get_standard(standard_id: str) -> PortraitStandard:
    key = (standard_id or "passport_icao").strip().lower()
    if key not in PORTRAIT_STANDARDS:
        valid = ", ".join(PORTRAIT_STANDARDS)
        raise ValueError(f"Unknown portrait standard '{standard_id}'. Choose one of: {valid}.")
    return PORTRAIT_STANDARDS[key]


def parse_pad_color(raw: str | None, img: Image.Image) -> tuple[int, int, int]:
    """Resolve padding/fill color from hex, named preset, or 'auto' border median."""
    cleaned = (raw or "auto").strip().lower()
    if cleaned in {"", "auto"}:
        rgb = img.convert("RGB")
        w, h = rgb.size
        sample_rows = min(4, h)
        step_x = max(1, w // 64)
        rs: list[int] = []
        gs: list[int] = []
        bs: list[int] = []
        for y in range(sample_rows):
            for x in range(0, w, step_x):
                r, g, b = rgb.getpixel((x, y))
                rs.append(r)
                gs.append(g)
                bs.append(b)
        if not rs:
            return (255, 255, 255)
        return (int(median(rs)), int(median(gs)), int(median(bs)))

    if cleaned in NAMED_PAD_COLORS:
        return NAMED_PAD_COLORS[cleaned]

    hex_match = re.fullmatch(r"#?([0-9a-f]{3}|[0-9a-f]{6})", cleaned)
    if not hex_match:
        raise ValueError(f"Invalid pad_color '{raw}'. Use 'auto', a named color, or #RRGGBB.")

    hex_val = hex_match.group(1)
    if len(hex_val) == 3:
        hex_val = "".join(ch * 2 for ch in hex_val)
    return (int(hex_val[0:2], 16), int(hex_val[2:4], 16), int(hex_val[4:6], 16))


def _clamp01(val: float) -> float:
    return max(0.0, min(1.0, val))


def _fallback_detection(reason: str) -> PortraitDetection:
    return PortraitDetection(
        face_count=1,
        head_box=NormalizedBox(x1=0.28, y1=0.14, x2=0.72, y2=0.68),
        left_eye=NormalizedPoint(x=0.41, y=0.37),
        right_eye=NormalizedPoint(x=0.59, y=0.37),
        method="fallback_heuristic",
        warnings=(reason,),
    )


def detect_portrait_gemini(img: Image.Image) -> PortraitDetection:
    """Detect full head bounds (crown of hair to chin) and eye centers via Gemini Vision."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    model = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    probe = img.convert("RGB")
    probe.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    probe.save(buf, format="JPEG", quality=85)
    b64_image = base64.b64encode(buf.getvalue()).decode("ascii")

    prompt = (
        "Analyze this portrait photo for passport/ID framing and photo quality. "
        "Return coordinates on a 0 to 1000 normalized scale (0=top/left, 1000=bottom/right).\n"
        "- face_count: number of clearly visible human faces.\n"
        "- head_box: bounding box of the PRIMARY subject's FULL HEAD from the very top of their hair/crown "
        "(ymin) down to the bottom of their chin (ymax), and outer edges of ears/hair (xmin to xmax). "
        "Do NOT include neck or shoulders below the chin.\n"
        "- left_eye: center of the eye on the LEFT side of the image (smaller x).\n"
        "- right_eye: center of the eye on the RIGHT side of the image (larger x).\n"
        "- warnings: up to 3 short warnings if there is a passport photo issue (e.g. multiple faces, "
        "head cut off at edge, sunglasses, heavy shadow, non-frontal angle); empty list if good.\n"
        "- recommended_adjustments: subtle, natural color/lighting multipliers to improve photo quality "
        "for a clean ID portrait without altering identity (defaults if already balanced: brightness=1.0, "
        "contrast=1.0, saturation=1.0, sharpness=1.0, warmth=0.0, shadow_lift=1.0):\n"
        "  * brightness (0.85..1.25): >1 if underexposed, <1 if overexposed\n"
        "  * contrast (0.85..1.25): slight lift if flat, reduce if harsh\n"
        "  * saturation (0.85..1.15): keep natural skin tones\n"
        "  * sharpness (0.95..1.30): gentle crispness boost if slightly soft\n"
        "  * warmth (-20..20): negative to cool yellow indoor cast, positive to warm cool/blue cast\n"
        "  * shadow_lift (0.85..1.25): >1 to brighten dark facial shadows\n"
        "- lighting_note: 1 concise sentence summarizing lighting/color quality and suggested fix."
    )

    schema = {
        "type": "OBJECT",
        "properties": {
            "face_count": {"type": "INTEGER"},
            "head_box": {
                "type": "OBJECT",
                "properties": {
                    "ymin": {"type": "NUMBER"},
                    "xmin": {"type": "NUMBER"},
                    "ymax": {"type": "NUMBER"},
                    "xmax": {"type": "NUMBER"},
                },
                "required": ["ymin", "xmin", "ymax", "xmax"],
            },
            "left_eye": {
                "type": "OBJECT",
                "properties": {
                    "x": {"type": "NUMBER"},
                    "y": {"type": "NUMBER"},
                },
                "required": ["x", "y"],
            },
            "right_eye": {
                "type": "OBJECT",
                "properties": {
                    "x": {"type": "NUMBER"},
                    "y": {"type": "NUMBER"},
                },
                "required": ["x", "y"],
            },
            "warnings": {
                "type": "ARRAY",
                "items": {"type": "STRING"},
            },
            "recommended_adjustments": {
                "type": "OBJECT",
                "properties": {
                    "brightness": {"type": "NUMBER"},
                    "contrast": {"type": "NUMBER"},
                    "saturation": {"type": "NUMBER"},
                    "sharpness": {"type": "NUMBER"},
                    "warmth": {"type": "NUMBER"},
                    "shadow_lift": {"type": "NUMBER"},
                },
                "required": [
                    "brightness",
                    "contrast",
                    "saturation",
                    "sharpness",
                    "warmth",
                    "shadow_lift",
                ],
            },
            "lighting_note": {"type": "STRING"},
        },
        "required": [
            "face_count",
            "head_box",
            "left_eye",
            "right_eye",
            "warnings",
            "recommended_adjustments",
            "lighting_note",
        ],
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64_image}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }

    url = f"{GEMINI_API_BASE}/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw_body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"Gemini API error HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Gemini API network error: {exc}") from exc

    try:
        parsed_resp = json.loads(raw_body)
        text = parsed_resp["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Malformed JSON returned by Gemini API.") from exc

    face_count = int(data.get("face_count", 0))
    if face_count <= 0:
        raise RuntimeError("No face detected in portrait photo.")

    hb = data["head_box"]
    x1 = _clamp01(float(hb["xmin"]) / 1000.0)
    y1 = _clamp01(float(hb["ymin"]) / 1000.0)
    x2 = _clamp01(float(hb["xmax"]) / 1000.0)
    y2 = _clamp01(float(hb["ymax"]) / 1000.0)
    if x2 <= x1 + 0.02 or y2 <= y1 + 0.02:
        raise RuntimeError("Detected head bounding box is degenerate.")

    le_raw = data["left_eye"]
    re_raw = data["right_eye"]
    left_eye = NormalizedPoint(_clamp01(float(le_raw["x"]) / 1000.0), _clamp01(float(le_raw["y"]) / 1000.0))
    right_eye = NormalizedPoint(_clamp01(float(re_raw["x"]) / 1000.0), _clamp01(float(re_raw["y"]) / 1000.0))
    if left_eye.x > right_eye.x:
        left_eye, right_eye = right_eye, left_eye

    warnings_list = [str(w).strip() for w in (data.get("warnings") or []) if str(w).strip()][:3]
    if face_count > 1 and not any("face" in w.lower() for w in warnings_list):
        warnings_list.insert(0, f"Detected {face_count} faces; framed around primary subject.")

    raw_adj = data.get("recommended_adjustments") or {}
    recommended_tone = ToneAdjustments(
        brightness=max(0.8, min(1.3, float(raw_adj.get("brightness", 1.0)))),
        contrast=max(0.8, min(1.3, float(raw_adj.get("contrast", 1.0)))),
        saturation=max(0.8, min(1.25, float(raw_adj.get("saturation", 1.0)))),
        sharpness=max(0.85, min(1.4, float(raw_adj.get("sharpness", 1.0)))),
        warmth=max(-25.0, min(25.0, float(raw_adj.get("warmth", 0.0)))),
        shadow_lift=max(0.8, min(1.3, float(raw_adj.get("shadow_lift", 1.0)))),
    )
    lighting_note = str(data.get("lighting_note") or "").strip()[:240]

    return PortraitDetection(
        face_count=face_count,
        head_box=NormalizedBox(x1=x1, y1=y1, x2=x2, y2=y2),
        left_eye=left_eye,
        right_eye=right_eye,
        method="gemini_vision",
        warnings=tuple(warnings_list),
        recommended_tone=recommended_tone,
        lighting_note=lighting_note,
    )


def detect_portrait(img: Image.Image) -> PortraitDetection:
    """Detect face geometry via Gemini Vision, falling back gracefully when unavailable."""
    if not ai_detection_available():
        return _fallback_detection(
            "GEMINI_API_KEY is not set; using centered heuristic framing. Drag or zoom to fine-tune."
        )
    try:
        return detect_portrait_gemini(img)
    except RuntimeError as exc:
        return _fallback_detection(f"Auto-detection fallback ({exc}). Drag or zoom to fine-tune.")


def _rotate_point_cw(px: float, py: float, cx: float, cy: float, angle_deg: float) -> tuple[float, float]:
    """Rotate (px, py) clockwise around (cx, cy) in image pixel space (+y down)."""
    theta = math.radians(angle_deg)
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)
    dx = px - cx
    dy = py - cy
    return (cx + dx * cos_t - dy * sin_t, cy + dx * sin_t + dy * cos_t)


def compute_standard_crop(
    img_w: int,
    img_h: int,
    detection: PortraitDetection,
    photo_aspect: float,
    standard: PortraitStandard,
    head_ratio: float | None = None,
) -> PortraitAnalysis:
    """Compute rotation and normalized crop box satisfying the portrait standard."""
    if img_w <= 0 or img_h <= 0:
        raise ValueError("Image dimensions must be positive.")
    if photo_aspect <= 0:
        raise ValueError("Photo aspect ratio must be positive.")

    target_ratio = standard.head_ratio_default if head_ratio is None else float(head_ratio)
    if not (0.25 <= target_ratio <= 0.90):
        raise ValueError("head_ratio must be between 0.25 and 0.90.")

    # Calculate clockwise rotation needed to level the eye line
    eye_dx = (detection.right_eye.x - detection.left_eye.x) * img_w
    eye_dy = (detection.right_eye.y - detection.left_eye.y) * img_h
    if math.hypot(eye_dx, eye_dy) > 1.0:
        eye_angle_deg = math.degrees(math.atan2(eye_dy, eye_dx))
        suggested_rotation = -eye_angle_deg
    else:
        suggested_rotation = 0.0

    if abs(suggested_rotation) < 0.5:
        suggested_rotation = 0.0
    suggested_rotation = max(-20.0, min(20.0, suggested_rotation))

    cx = img_w / 2.0
    cy = img_h / 2.0
    box = detection.head_box
    head_mid_x = ((box.x1 + box.x2) / 2.0) * img_w
    head_mid_y = ((box.y1 + box.y2) / 2.0) * img_h

    crown_x, crown_y = _rotate_point_cw(head_mid_x, box.y1 * img_h, cx, cy, suggested_rotation)
    chin_x, chin_y = _rotate_point_cw(head_mid_x, box.y2 * img_h, cx, cy, suggested_rotation)
    left_x, _ = _rotate_point_cw(box.x1 * img_w, head_mid_y, cx, cy, suggested_rotation)
    right_x, _ = _rotate_point_cw(box.x2 * img_w, head_mid_y, cx, cy, suggested_rotation)

    _, rot_le_y = _rotate_point_cw(
        detection.left_eye.x * img_w, detection.left_eye.y * img_h, cx, cy, suggested_rotation
    )
    _, rot_re_y = _rotate_point_cw(
        detection.right_eye.x * img_w, detection.right_eye.y * img_h, cx, cy, suggested_rotation
    )
    rot_eye_y = (rot_le_y + rot_re_y) / 2.0

    head_h = max(1.0, chin_y - crown_y)
    head_cx = (crown_x + chin_x + left_x + right_x) / 4.0

    crop_h = head_h / target_ratio
    crop_w = crop_h * photo_aspect
    crop_x = head_cx - (crop_w / 2.0)
    crop_y = crown_y - (standard.top_margin_ratio * crop_h)

    crop = CropRect(
        x=crop_x / img_w,
        y=crop_y / img_h,
        w=crop_w / img_w,
        h=crop_h / img_h,
    )

    eps = 1e-4
    needs_padding = (
        crop.x < -eps
        or crop.y < -eps
        or (crop.x + crop.w) > 1.0 + eps
        or (crop.y + crop.h) > 1.0 + eps
    )

    actual_head_ratio = head_h / crop_h
    eye_line_ratio = (rot_eye_y - crop_y) / crop_h

    warnings = list(detection.warnings)
    if needs_padding:
        warnings.append("Source photo is tight; edges will be padded with fill color.")

    checks = {
        "single_face": detection.face_count == 1,
        "head_ratio_ok": standard.head_ratio_min - 1e-4 <= actual_head_ratio <= standard.head_ratio_max + 1e-4,
        "tilt_corrected": abs(suggested_rotation) < 15.0,
        "needs_padding": needs_padding,
    }

    return PortraitAnalysis(
        image_width=img_w,
        image_height=img_h,
        standard=standard.id,
        target_head_ratio=target_ratio,
        actual_head_ratio=actual_head_ratio,
        eye_line_ratio=eye_line_ratio,
        rotation_deg=suggested_rotation,
        needs_padding=needs_padding,
        detection_method=detection.method,
        face_count=detection.face_count,
        head_box=detection.head_box,
        left_eye=detection.left_eye,
        right_eye=detection.right_eye,
        suggested_crop=crop,
        checks=checks,
        warnings=tuple(warnings),
        recommended_tone=detection.recommended_tone,
        lighting_note=detection.lighting_note,
    )


def render_standardized_portrait(
    img: Image.Image,
    crop: CropRect,
    rotation_deg: float,
    target_size: tuple[int, int],
    pad_color: str = "auto",
    tone: ToneAdjustments | None = None,
) -> tuple[Image.Image, bool]:
    """Apply tone adjustments, rotate, crop/pad, and Lanczos-resize to target_size."""
    if crop.w <= 0 or crop.h <= 0:
        raise ValueError("Crop width and height must be positive.")
    target_w, target_h = target_size
    if target_w <= 0 or target_h <= 0:
        raise ValueError("Target dimensions must be positive.")

    oriented = ImageOps.exif_transpose(img).convert("RGB")
    if tone is not None and not tone.is_identity():
        oriented = apply_tone_adjustments(oriented, tone)
    img_w, img_h = oriented.size
    pad_rgb = parse_pad_color(pad_color, oriented)

    if abs(rotation_deg) > 1e-3:
        # Pillow rotate(angle) is CCW; negate for CW rotation_deg.
        work = oriented.rotate(
            -rotation_deg,
            resample=Image.Resampling.BICUBIC,
            expand=False,
            fillcolor=pad_rgb,
        )
    else:
        work = oriented

    x1 = int(round(crop.x * img_w))
    y1 = int(round(crop.y * img_h))
    cw = max(1, int(round(crop.w * img_w)))
    ch = max(1, int(round(crop.h * img_h)))
    x2 = x1 + cw
    y2 = y1 + ch

    if x1 >= 0 and y1 >= 0 and x2 <= img_w and y2 <= img_h:
        cropped = work.crop((x1, y1, x2, y2))
        padded = False
    else:
        cropped = Image.new("RGB", (cw, ch), pad_rgb)
        src_x1 = max(0, x1)
        src_y1 = max(0, y1)
        src_x2 = min(img_w, x2)
        src_y2 = min(img_h, y2)
        if src_x2 > src_x1 and src_y2 > src_y1:
            region = work.crop((src_x1, src_y1, src_x2, src_y2))
            cropped.paste(region, (src_x1 - x1, src_y1 - y1))
        padded = True

    aspect_matched = center_crop_to_aspect(cropped, target_w, target_h)
    if aspect_matched.size != (target_w, target_h):
        final_img = aspect_matched.resize((target_w, target_h), Image.Resampling.LANCZOS)
    else:
        final_img = aspect_matched

    return final_img, padded


def resolve_photo_pixel_size(photo_raw: str, dpi: int) -> tuple[int, int]:
    if dpi <= 0:
        raise ValueError("DPI must be positive.")
    w_val, h_val, unit = parse_dimension_pair(photo_raw)
    return to_pixels(w_val, unit, dpi), to_pixels(h_val, unit, dpi)


def analyze_portrait_bytes(
    raw_bytes: bytes,
    photo_raw: str = "4x6cm",
    standard: str = "passport_icao",
    head_ratio: float | None = None,
) -> PortraitAnalysis:
    """Open uploaded bytes, detect portrait geometry, and compute standard crop."""
    std = get_standard(standard)
    w_val, h_val, unit = parse_dimension_pair(photo_raw)
    photo_aspect = w_val / h_val if unit else w_val / h_val

    with Image.open(io.BytesIO(raw_bytes)) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img).convert("RGB")

    detection = detect_portrait(oriented)
    img_w, img_h = oriented.size
    return compute_standard_crop(
        img_w=img_w,
        img_h=img_h,
        detection=detection,
        photo_aspect=photo_aspect,
        standard=std,
        head_ratio=head_ratio,
    )


def standardize_portrait_bytes(
    raw_bytes: bytes,
    photo_raw: str = "4x6cm",
    dpi: int = 600,
    standard: str = "passport_icao",
    head_ratio: float | None = None,
    crop: CropRect | None = None,
    rotation_deg: float | None = None,
    pad_color: str = "auto",
    tone: ToneAdjustments | None = None,
) -> StandardizeResult:
    """Standardize a portrait photo using explicit crop/rotation or auto-analysis."""
    std = get_standard(standard)
    target_w, target_h = resolve_photo_pixel_size(photo_raw, dpi)

    with Image.open(io.BytesIO(raw_bytes)) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img).convert("RGB")

    if crop is None:
        detection = detect_portrait(oriented)
        analysis = compute_standard_crop(
            img_w=oriented.size[0],
            img_h=oriented.size[1],
            detection=detection,
            photo_aspect=target_w / target_h,
            standard=std,
            head_ratio=head_ratio,
        )
        effective_crop = analysis.suggested_crop
        effective_rotation = analysis.rotation_deg if rotation_deg is None else float(rotation_deg)
        effective_ratio = analysis.actual_head_ratio
        method = analysis.detection_method
    else:
        effective_crop = crop
        effective_rotation = 0.0 if rotation_deg is None else float(rotation_deg)
        effective_ratio = std.head_ratio_default if head_ratio is None else float(head_ratio)
        method = "manual_crop"

    rendered, padded = render_standardized_portrait(
        img=oriented,
        crop=effective_crop,
        rotation_deg=effective_rotation,
        target_size=(target_w, target_h),
        pad_color=pad_color,
        tone=tone,
    )
    return StandardizeResult(
        image=rendered,
        photo_width_px=target_w,
        photo_height_px=target_h,
        standard=std.id,
        head_ratio=effective_ratio,
        rotation_deg=effective_rotation,
        padded=padded,
        detection_method=method,
        crop=effective_crop,
    )


def _resolve_ai_bg_description(bg_mode: str, bg_color: str | None) -> str | None:
    mode = (bg_mode or "keep").strip().lower()
    if mode == "keep":
        return None
    if mode in BACKGROUND_PRESETS:
        preset = BACKGROUND_PRESETS[mode]
        hex_color = preset["color"]
        return f"a clean, uniform solid {preset['label'].lower()} ({hex_color}) studio backdrop with no shadows or patterns"
    if mode == "custom":
        if not bg_color or not re.fullmatch(r"#?[0-9a-fA-F]{6}", bg_color.strip()):
            raise ValueError("bg_color must be a valid #RRGGBB hex color when bg_mode is 'custom'.")
        cleaned = bg_color.strip()
        if not cleaned.startswith("#"):
            cleaned = f"#{cleaned}"
        return f"a clean, uniform solid studio backdrop in exact color {cleaned.upper()} with no shadows or patterns"
    valid = ", ".join(["keep", *(k for k in BACKGROUND_PRESETS if k != "keep"), "custom"])
    raise ValueError(f"Unknown bg_mode '{bg_mode}'. Choose one of: {valid}.")


def _resolve_ai_clothing_description(clothing_preset: str, clothing_prompt: str) -> str | None:
    preset_key = (clothing_preset or "keep").strip().lower()
    if preset_key not in CLOTHING_PRESETS:
        valid = ", ".join(CLOTHING_PRESETS)
        raise ValueError(f"Unknown clothing_preset '{clothing_preset}'. Choose one of: {valid}.")
    custom_text = (clothing_prompt or "").strip()[:240]
    if custom_text:
        return custom_text
    if preset_key == "keep":
        return None
    preset_prompt = CLOTHING_PRESETS[preset_key]["prompt"]
    return preset_prompt or None


def ai_edit_portrait_bytes(
    raw_bytes: bytes,
    bg_mode: str = "keep",
    bg_color: str | None = None,
    clothing_preset: str = "keep",
    clothing_prompt: str = "",
    studio_lighting: bool = False,
    extra_instructions: str = "",
    crop_hint: CropRect | None = None,
) -> tuple[bytes, str, dict[str, str]]:
    """Use Gemini native image editing to swap background, clothes, and/or studio lighting."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise AIConfigError("GEMINI_API_KEY is not configured for AI Studio editing.")

    bg_desc = _resolve_ai_bg_description(bg_mode, bg_color)
    clothing_desc = _resolve_ai_clothing_description(clothing_preset, clothing_prompt)
    extra_clean = (extra_instructions or "").strip()[:240]

    if not bg_desc and not clothing_desc and not studio_lighting and not extra_clean:
        raise ValueError("Select at least one AI edit option (background, clothes, or studio lighting).")

    with Image.open(io.BytesIO(raw_bytes)) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img).convert("RGB")

    # Optionally focus input around the head & shoulders with generous 35% margin so resolution stays sharp
    work = oriented
    if crop_hint is not None:
        iw, ih = oriented.size
        cx = (crop_hint.x + crop_hint.w / 2.0) * iw
        cy = (crop_hint.y + crop_hint.h / 2.0) * ih
        exp_w = crop_hint.w * iw * 1.35
        exp_h = crop_hint.h * ih * 1.35
        x1 = max(0, int(math.floor(cx - exp_w / 2.0)))
        y1 = max(0, int(math.floor(cy - exp_h / 2.0)))
        x2 = min(iw, int(math.ceil(cx + exp_w / 2.0)))
        y2 = min(ih, int(math.ceil(cy + exp_h / 2.0)))
        if x2 - x1 >= 120 and y2 - y1 >= 120:
            work = oriented.crop((x1, y1, x2, y2))

    work.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
    in_buf = io.BytesIO()
    work.save(in_buf, format="JPEG", quality=92)
    b64_image = base64.b64encode(in_buf.getvalue()).decode("ascii")

    instructions = [
        "Edit this portrait photo into a clean, natural passport/ID studio portrait.",
        "CRITICAL: Preserve the person's exact facial identity, facial structure, eyes, expression, skin tone, hair shape, and head pose without distortion or beautification filters.",
    ]
    if bg_desc:
        instructions.append(
            f"Replace the entire background behind the person and around fine hair edges with {bg_desc}."
        )
    else:
        instructions.append("Keep the existing background intact.")

    if clothing_desc:
        instructions.append(
            f"Change ONLY the clothing below the neck to {clothing_desc}, fitting naturally over the shoulders and collar."
        )
    else:
        instructions.append("Keep the person's existing clothing unchanged.")

    if studio_lighting:
        instructions.append(
            "Balance the lighting with soft, even frontal studio lighting, reducing harsh shadows on the face and neck while keeping natural skin texture."
        )

    if extra_clean:
        instructions.append(f"Additional instruction: {extra_clean}")

    image_model = (
        os.environ.get("GEMINI_IMAGE_MODEL", DEFAULT_GEMINI_IMAGE_MODEL).strip()
        or DEFAULT_GEMINI_IMAGE_MODEL
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": "\n".join(instructions)},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64_image}},
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
        },
    }

    url = f"{GEMINI_API_BASE}/{image_model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:240]
        raise AIUpstreamError(f"Gemini image edit error HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIUpstreamError(f"Gemini image edit network error: {exc}") from exc

    try:
        parsed_resp = json.loads(raw_body)
        parts = parsed_resp["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise AIUpstreamError("Malformed response from Gemini image edit API.") from exc

    img_b64: str | None = None
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            img_b64 = inline["data"]
            break

    if not img_b64:
        raise AIUpstreamError("Gemini image edit API did not return an image.")

    try:
        raw_out = base64.b64decode(img_b64)
        with Image.open(io.BytesIO(raw_out)) as edited_img:
            rgb_out = ImageOps.exif_transpose(edited_img).convert("RGB")
    except Exception as exc:
        raise AIUpstreamError("Returned AI edited image could not be decoded.") from exc

    out_buf = io.BytesIO()
    rgb_out.save(out_buf, format="JPEG", quality=96, subsampling=0)
    meta = {
        "width": str(rgb_out.size[0]),
        "height": str(rgb_out.size[1]),
        "model": image_model,
    }
    return out_buf.getvalue(), "image/jpeg", meta
