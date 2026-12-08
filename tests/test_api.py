from __future__ import annotations

import base64
import io
import json
import math
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.app import app
import backend.portrait as portrait_mod
from id_photo_grid import build_grid

client = TestClient(app)


def _make_sample_image(fmt: str = "JPEG", size: tuple[int, int] = (400, 600)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (30, 110, 190)).save(buf, format=fmt)
    return buf.getvalue()


def test_health() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_frontend_served() -> None:
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "text/html" in root_resp.headers["content-type"]
    assert "ID Photo Grid" in root_resp.text

    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200


def test_presets() -> None:
    resp = client.get("/api/presets")
    assert resp.status_code == 200
    data = resp.json()
    assert "sheets" in data
    assert "photos" in data
    assert "quick_presets" in data
    assert "defaults" in data
    sheet_ids = {item["id"] for item in data["sheets"]}
    photo_ids = {item["id"] for item in data["photos"]}
    assert {"4x6in", "5x7in", "a4", "a5"}.issubset(sheet_ids)
    assert {"4x6cm", "3x4cm", "3.5x4.5cm", "2x2in"}.issubset(photo_ids)


def test_layout_endpoint() -> None:
    resp = client.get("/api/layout", params={"sheet": "4x6in", "photo": "4x6cm", "dpi": 600})
    assert resp.status_code == 200
    data = resp.json()
    assert data["cols"] == 2
    assert data["rows"] == 2
    assert data["total_photos"] == 4
    assert data["sheet_width_px"] == 2400
    assert data["sheet_height_px"] == 3600

    resp_3x4 = client.get("/api/layout", params={"sheet": "5x7in", "photo": "3x4cm", "dpi": 600})
    assert resp_3x4.status_code == 200
    data_3x4 = resp_3x4.json()
    assert data_3x4["sheet_width_px"] == 3000
    assert data_3x4["sheet_height_px"] == 4200
    assert data_3x4["total_photos"] > 0

    bad_sheet = client.get("/api/layout", params={"sheet": "invalid", "photo": "4x6cm", "dpi": 600})
    assert bad_sheet.status_code == 400

    too_big = client.get("/api/layout", params={"sheet": "4x6in", "photo": "20x20cm", "dpi": 600})
    assert too_big.status_code == 400


def test_generate_grid_jpeg() -> None:
    img_bytes = _make_sample_image("JPEG")
    resp = client.post(
        "/api/grid",
        files={"file": ("portrait.jpg", img_bytes, "image/jpeg")},
        data={
            "sheet": "4x6in",
            "photo": "4x6cm",
            "dpi": 600,
            "format": "jpg",
            "quality": "100",
            "no_subsampling": "true",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"
    assert resp.headers["x-grid-total"] == "4"
    assert resp.headers["x-image-dpi"] == "600"
    assert "portrait_" in resp.headers["content-disposition"]

    with Image.open(io.BytesIO(resp.content)) as out_img:
        assert out_img.format == "JPEG"
        assert out_img.size == (2400, 3600)


def test_generate_grid_png_custom() -> None:
    img_bytes = _make_sample_image("PNG")
    resp = client.post(
        "/api/grid",
        files={"file": ("portrait.png", img_bytes, "image/png")},
        data={
            "sheet": "5x7in",
            "photo": "3x4cm",
            "dpi": 300,
            "format": "png",
            "png_compress": "6",
            "no_guides": "true",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.headers["x-image-dpi"] == "300"

    with Image.open(io.BytesIO(resp.content)) as out_img:
        assert out_img.format == "PNG"
        assert out_img.size == (1500, 2100)


def test_generate_grid_errors() -> None:
    bad_file = client.post(
        "/api/grid",
        files={"file": ("bad.txt", b"not an image", "text/plain")},
        data={"sheet": "4x6in", "photo": "4x6cm", "dpi": 300},
    )
    assert bad_file.status_code == 400

    valid_img = _make_sample_image("JPEG")
    bad_fmt = client.post(
        "/api/grid",
        files={"file": ("p.jpg", valid_img, "image/jpeg")},
        data={"sheet": "4x6in", "photo": "4x6cm", "dpi": 300, "format": "webp"},
    )
    assert bad_fmt.status_code == 400

    too_large = client.post(
        "/api/grid",
        files={"file": ("p.jpg", valid_img, "image/jpeg")},
        data={"sheet": "4x6in", "photo": "20x20cm", "dpi": 300},
    )
    assert too_large.status_code == 400


def test_cli_backwards_compatibility(tmp_path: Path) -> None:
    src = tmp_path / "src.jpg"
    out = tmp_path / "cli_out.jpg"
    src.write_bytes(_make_sample_image("JPEG"))

    img = build_grid(
        input_path=src,
        sheet_raw="4x6in",
        photo_raw="4x6cm",
        dpi=300,
        gap_mm=1.7,
        margin_min_mm=3.0,
        draw_guides=True,
    )
    assert img.size == (1200, 1800)

    proc = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parent.parent / "id_photo_grid.py"),
            str(src),
            "-o",
            str(out),
            "--dpi",
            "300",
            "--no-subsampling",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Saved" in proc.stdout
    assert out.exists()
    with Image.open(out) as rendered:
        assert rendered.size == (1200, 1800)


def _make_portrait_fixture(size: tuple[int, int] = (800, 1000)) -> bytes:
    img = Image.new("RGB", size, (230, 236, 242))
    draw = ImageDraw.Draw(img)
    # Draw simple head oval + eyes so any visual inspection / Gemini check is meaningful
    draw.ellipse([260, 180, 540, 540], fill=(215, 175, 145))
    draw.ellipse([330, 320, 360, 340], fill=(30, 30, 30))
    draw.ellipse([440, 320, 470, 340], fill=(30, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def test_standards_endpoint_and_presets() -> None:
    presets_resp = client.get("/api/presets")
    assert presets_resp.status_code == 200
    presets_data = presets_resp.json()
    assert "standards" in presets_data
    assert "ai_available" in presets_data

    std_resp = client.get("/api/standards")
    assert std_resp.status_code == 200
    std_data = std_resp.json()
    std_ids = {item["id"] for item in std_data["standards"]}
    assert {"passport_icao", "vn_4x6", "us_passport", "profile", "custom"}.issubset(std_ids)


def test_portrait_analyze_mocked_gemini(monkeypatch) -> None:
    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._bytes = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._bytes

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    # Simulate a slightly tilted face (right eye lower than left eye)
    fake_gemini_json = {
        "face_count": 1,
        "head_box": {"ymin": 180, "xmin": 325, "ymax": 540, "xmax": 675},
        "left_eye": {"x": 410, "y": 330},
        "right_eye": {"x": 590, "y": 350},
        "warnings": [],
    }
    api_envelope = {
        "candidates": [{"content": {"parts": [{"text": json.dumps(fake_gemini_json)}]}}]
    }

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-123")
    monkeypatch.setattr(
        portrait_mod.urllib.request,
        "urlopen",
        lambda req, timeout=20: _FakeResp(api_envelope),
    )

    resp = client.post(
        "/api/portrait/analyze",
        files={"file": ("selfie.jpg", _make_portrait_fixture((800, 1000)), "image/jpeg")},
        data={"photo": "3.5x4.5cm", "standard": "passport_icao"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["detection_method"] == "gemini_vision"
    assert data["face_count"] == 1
    assert 0.70 <= data["actual_head_ratio"] <= 0.75
    assert math.isclose(data["target_head_ratio"], 0.725, rel_tol=1e-3)
    # Right eye is lower in pixel y -> eye_angle_deg > 0 -> negative CW rotation levels eyes
    assert data["rotation_deg"] < 0
    assert data["checks"]["single_face"] is True
    assert data["checks"]["head_ratio_ok"] is True


def test_portrait_analyze_fallback_without_api_key(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/api/portrait/analyze",
        files={"file": ("selfie.jpg", _make_portrait_fixture((600, 800)), "image/jpeg")},
        data={"photo": "4x6cm", "standard": "passport_icao"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["detection_method"] == "fallback_heuristic"
    assert 0.70 <= data["actual_head_ratio"] <= 0.75
    assert len(data["warnings"]) >= 1


def test_portrait_standardize_explicit_crop_and_padding() -> None:
    img_bytes = _make_sample_image("JPEG", (400, 600))

    # Inside-bounds crop
    inside_resp = client.post(
        "/api/portrait/standardize",
        files={"file": ("p.jpg", img_bytes, "image/jpeg")},
        data={
            "photo": "3.5x4.5cm",
            "dpi": 300,
            "format": "png",
            "standard": "passport_icao",
            "crop_x": "0.1",
            "crop_y": "0.1",
            "crop_w": "0.7",
            "crop_h": "0.7",
            "rotation_deg": "0",
        },
    )
    assert inside_resp.status_code == 200
    assert inside_resp.headers["x-padded"] == "false"
    assert inside_resp.headers["x-detection-method"] == "manual_crop"
    with Image.open(io.BytesIO(inside_resp.content)) as out_inside:
        assert out_inside.size == (413, 531)

    # Out-of-bounds crop requiring custom padding color
    padded_resp = client.post(
        "/api/portrait/standardize",
        files={"file": ("p.jpg", img_bytes, "image/jpeg")},
        data={
            "photo": "2x2in",
            "dpi": 300,
            "format": "png",
            "standard": "us_passport",
            "crop_x": "-0.25",
            "crop_y": "-0.25",
            "crop_w": "1.5",
            "crop_h": "1.5",
            "rotation_deg": "2.0",
            "pad_color": "#ffffff",
        },
    )
    assert padded_resp.status_code == 200
    assert padded_resp.headers["x-padded"] == "true"
    assert padded_resp.headers["x-standard"] == "us_passport"
    with Image.open(io.BytesIO(padded_resp.content)) as out_padded:
        assert out_padded.size == (600, 600)
        assert out_padded.getpixel((0, 0)) == (255, 255, 255)


def test_portrait_standardize_auto(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/api/portrait/standardize",
        files={"file": ("portrait.jpg", _make_portrait_fixture((600, 800)), "image/jpeg")},
        data={"photo": "4x6cm", "dpi": 300, "format": "jpg", "standard": "vn_4x6"},
    )
    assert resp.status_code == 200
    assert resp.headers["x-standard"] == "vn_4x6"
    assert resp.headers["x-detection-method"] == "fallback_heuristic"
    with Image.open(io.BytesIO(resp.content)) as out_img:
        assert out_img.size == (472, 709)


def test_portrait_standardize_partial_crop_error() -> None:
    resp = client.post(
        "/api/portrait/standardize",
        files={"file": ("p.jpg", _make_sample_image("JPEG"), "image/jpeg")},
        data={"photo": "4x6cm", "crop_x": "0.1", "crop_y": "0.1"},
    )
    assert resp.status_code == 400


def test_generate_grid_with_standardization(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    img_bytes = _make_sample_image("JPEG", (600, 800))

    # Explicit crop + rotation + padding on /api/grid
    resp_manual = client.post(
        "/api/grid",
        files={"file": ("portrait.jpg", img_bytes, "image/jpeg")},
        data={
            "sheet": "4x6in",
            "photo": "4x6cm",
            "dpi": 300,
            "format": "jpg",
            "standard": "passport_icao",
            "head_ratio": "0.725",
            "crop_x": "-0.1",
            "crop_y": "-0.1",
            "crop_w": "1.2",
            "crop_h": "1.2",
            "rotation_deg": "1.5",
            "pad_color": "#ffffff",
        },
    )
    assert resp_manual.status_code == 200
    assert resp_manual.headers["x-standard"] == "passport_icao"
    assert resp_manual.headers["x-padded"] == "true"
    with Image.open(io.BytesIO(resp_manual.content)) as out_img:
        assert out_img.size == (1200, 1800)

    # Auto-standardize flag on /api/grid
    resp_auto = client.post(
        "/api/grid",
        files={"file": ("portrait.jpg", img_bytes, "image/jpeg")},
        data={
            "sheet": "4x6in",
            "photo": "4x6cm",
            "dpi": 300,
            "auto_standardize": "true",
            "standard": "vn_4x6",
        },
    )
    assert resp_auto.status_code == 200
    assert resp_auto.headers["x-standard"] == "vn_4x6"
    with Image.open(io.BytesIO(resp_auto.content)) as out_auto:
        assert out_auto.size == (1200, 1800)


def test_presets_include_ai_edit_options() -> None:
    resp = client.get("/api/presets")
    assert resp.status_code == 200
    data = resp.json()
    opts = data["ai_edit_options"]
    bg_ids = {item["id"] for item in opts["backgrounds"]}
    cloth_ids = {item["id"] for item in opts["clothing_presets"]}
    assert {"keep", "white", "id_blue", "light_blue", "light_gray", "red"}.issubset(bg_ids)
    assert {"keep", "white_shirt", "dark_suit_white_shirt", "custom"}.issubset(cloth_ids)

    std_resp = client.get("/api/standards")
    assert std_resp.status_code == 200
    assert "ai_edit_options" in std_resp.json()


def test_portrait_analyze_returns_recommended_tone(monkeypatch) -> None:
    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._bytes = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._bytes

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    fake_gemini_json = {
        "face_count": 1,
        "head_box": {"ymin": 170, "xmin": 320, "ymax": 530, "xmax": 680},
        "left_eye": {"x": 420, "y": 340},
        "right_eye": {"x": 580, "y": 340},
        "warnings": [],
        "recommended_adjustments": {
            "brightness": 1.12,
            "contrast": 1.08,
            "saturation": 1.03,
            "sharpness": 1.15,
            "warmth": -8.0,
            "shadow_lift": 1.1,
        },
        "lighting_note": "Slightly underexposed with warm indoor cast; mild lift and cooling suggested.",
    }
    api_envelope = {
        "candidates": [{"content": {"parts": [{"text": json.dumps(fake_gemini_json)}]}}]
    }

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-123")
    monkeypatch.setattr(
        portrait_mod.urllib.request,
        "urlopen",
        lambda req, timeout=20: _FakeResp(api_envelope),
    )

    resp = client.post(
        "/api/portrait/analyze",
        files={"file": ("selfie.jpg", _make_portrait_fixture((800, 1000)), "image/jpeg")},
        data={"photo": "3.5x4.5cm", "standard": "passport_icao"},
    )
    assert resp.status_code == 200
    data = resp.json()
    adj = data["recommended_adjustments"]
    assert math.isclose(adj["brightness"], 1.12, rel_tol=1e-3)
    assert math.isclose(adj["warmth"], -8.0, rel_tol=1e-3)
    assert "indoor" in data["lighting_note"].lower()


def test_tone_adjustments_on_standardize_and_grid() -> None:
    # Solid dark gray source image so brightness/warmth shift is verifiable,
    # while explicit #ffffff edge padding must remain pure white.
    src_buf = io.BytesIO()
    Image.new("RGB", (400, 600), (80, 80, 80)).save(src_buf, format="PNG")
    src_bytes = src_buf.getvalue()

    resp = client.post(
        "/api/portrait/standardize",
        files={"file": ("dark.png", src_bytes, "image/png")},
        data={
            "photo": "2x2in",
            "dpi": 300,
            "format": "png",
            "standard": "us_passport",
            "crop_x": "-0.25",
            "crop_y": "-0.25",
            "crop_w": "1.5",
            "crop_h": "1.5",
            "pad_color": "#ffffff",
            "brightness": "1.4",
            "warmth": "20",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["x-padded"] == "true"
    with Image.open(io.BytesIO(resp.content)) as out_img:
        assert out_img.size == (600, 600)
        # Padded corner stays pure white
        assert out_img.getpixel((0, 0)) == (255, 255, 255)
        # Center pixel got brighter and warmer (R > B)
        cr, cg, cb = out_img.getpixel((300, 300))
        assert cr > 100
        assert cr > cb

    grid_resp = client.post(
        "/api/grid",
        files={"file": ("dark.png", src_bytes, "image/png")},
        data={
            "sheet": "4x6in",
            "photo": "4x6cm",
            "dpi": 300,
            "format": "jpg",
            "brightness": "1.25",
            "contrast": "1.1",
            "shadow_lift": "1.15",
        },
    )
    assert grid_resp.status_code == 200
    with Image.open(io.BytesIO(grid_resp.content)) as grid_img:
        assert grid_img.size == (1200, 1800)


def test_ai_edit_mocked_gemini(monkeypatch) -> None:
    # Build a returned JPEG image from Gemini image editing
    out_buf = io.BytesIO()
    Image.new("RGB", (600, 800), (46, 134, 222)).save(out_buf, format="JPEG")
    out_b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")

    captured_requests: list[dict] = []

    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._bytes = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._bytes

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    def _fake_urlopen(req, timeout=60):
        captured_requests.append(json.loads(req.data.decode("utf-8")))
        return _FakeResp(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "image/jpeg",
                                        "data": out_b64,
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-123")
    monkeypatch.setattr(portrait_mod.urllib.request, "urlopen", _fake_urlopen)

    resp = client.post(
        "/api/portrait/ai-edit",
        files={"file": ("selfie.jpg", _make_portrait_fixture((800, 1000)), "image/jpeg")},
        data={
            "bg_mode": "id_blue",
            "clothing_preset": "white_shirt",
            "studio_lighting": "true",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"
    assert resp.headers["x-image-width"] == "600"
    assert resp.headers["x-image-height"] == "800"
    assert resp.headers["x-ai-model"] == portrait_mod.DEFAULT_GEMINI_IMAGE_MODEL

    prompt_sent = captured_requests[0]["contents"][0]["parts"][0]["text"]
    assert "#2e86de" in prompt_sent.lower()
    assert "white collared" in prompt_sent.lower()
    assert "studio lighting" in prompt_sent.lower()


def test_ai_edit_validation_and_missing_key(monkeypatch) -> None:
    img_bytes = _make_portrait_fixture((400, 500))

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    missing_key_resp = client.post(
        "/api/portrait/ai-edit",
        files={"file": ("p.jpg", img_bytes, "image/jpeg")},
        data={"bg_mode": "white"},
    )
    assert missing_key_resp.status_code == 503

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-123")
    no_op_resp = client.post(
        "/api/portrait/ai-edit",
        files={"file": ("p.jpg", img_bytes, "image/jpeg")},
        data={"bg_mode": "keep", "clothing_preset": "keep", "studio_lighting": "false"},
    )
    assert no_op_resp.status_code == 400
