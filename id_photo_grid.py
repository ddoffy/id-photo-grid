#!/usr/bin/env python3
"""Generate a print-ready grid of ID/passport photos at a target DPI."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54

PAPER_PRESETS: dict[str, tuple[float, float, str]] = {
    "4x6in": (4.0, 6.0, "in"),
    "5x7in": (5.0, 7.0, "in"),
    "a4": (21.0, 29.7, "cm"),
    "a5": (14.8, 21.0, "cm"),
}


def parse_dimension_pair(raw: str) -> tuple[float, float, str]:
    """Parse strings like '4x6cm', '4x6in', '3.5x4.5 cm', or a paper preset like '4x6in'/'a4'."""
    key = raw.strip().lower().replace(" ", "")
    if key in PAPER_PRESETS:
        return PAPER_PRESETS[key]

    match = re.fullmatch(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(cm|in|mm)?", key)
    if not match:
        raise argparse.ArgumentTypeError(
            f"Invalid size '{raw}'. Use '<w>x<h><cm|in|mm>' (e.g. 4x6cm, 4x6in) or preset ({', '.join(PAPER_PRESETS)})."
        )

    w_val = float(match.group(1))
    h_val = float(match.group(2))
    unit = match.group(3) or "cm"
    if w_val <= 0 or h_val <= 0:
        raise argparse.ArgumentTypeError("Dimensions must be positive.")

    if unit == "mm":
        return w_val / 10.0, h_val / 10.0, "cm"
    return w_val, h_val, unit


def to_pixels(value: float, unit: str, dpi: int) -> int:
    inches = value / CM_PER_INCH if unit == "cm" else value
    return max(1, int(round(inches * dpi)))


def center_crop_to_aspect(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if abs(src_ratio - target_ratio) < 1e-4:
        return img

    if src_ratio > target_ratio:
        new_w = int(round(src_h * target_ratio))
        left = (src_w - new_w) // 2
        return img.crop((left, 0, left + new_w, src_h))

    new_h = int(round(src_w / target_ratio))
    top = (src_h - new_h) // 2
    return img.crop((0, top, src_w, top + new_h))


def build_grid(
    input_path: Path,
    sheet_raw: str,
    photo_raw: str,
    dpi: int,
    gap_mm: float,
    margin_min_mm: float,
    draw_guides: bool,
) -> Image.Image:
    sheet_w_val, sheet_h_val, sheet_unit = parse_dimension_pair(sheet_raw)
    photo_w_val, photo_h_val, photo_unit = parse_dimension_pair(photo_raw)

    sheet_w = to_pixels(sheet_w_val, sheet_unit, dpi)
    sheet_h = to_pixels(sheet_h_val, sheet_unit, dpi)
    photo_w = to_pixels(photo_w_val, photo_unit, dpi)
    photo_h = to_pixels(photo_h_val, photo_unit, dpi)

    gap_px = max(0, int(round((gap_mm / MM_PER_INCH) * dpi)))
    min_margin_px = max(0, int(round((margin_min_mm / MM_PER_INCH) * dpi)))

    avail_w = sheet_w - 2 * min_margin_px
    avail_h = sheet_h - 2 * min_margin_px
    if avail_w < photo_w or avail_h < photo_h:
        raise ValueError("Photo size exceeds printable area after applying minimum margin.")

    cols = max(1, (avail_w + gap_px) // (photo_w + gap_px))
    rows = max(1, (avail_h + gap_px) // (photo_h + gap_px))

    with Image.open(input_path) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img).convert("RGB")

    cropped = center_crop_to_aspect(oriented, photo_w, photo_h)
    photo_resized = cropped.resize((photo_w, photo_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGB", (sheet_w, sheet_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    grid_w = cols * photo_w + (cols - 1) * gap_px
    grid_h = rows * photo_h + (rows - 1) * gap_px
    origin_x = (sheet_w - grid_w) // 2
    origin_y = (sheet_h - grid_h) // 2

    xs = [origin_x + c * (photo_w + gap_px) for c in range(cols)]
    ys = [origin_y + r * (photo_h + gap_px) for r in range(rows)]

    for y in ys:
        for x in xs:
            canvas.paste(photo_resized, (x, y))
            if draw_guides:
                draw.rectangle([x - 1, y - 1, x + photo_w, y + photo_h], outline=(205, 205, 205), width=1)

    if draw_guides:
        tick_len = max(16, int(round(0.08 * dpi)))
        tick_gap = max(6, int(round(0.025 * dpi)))
        x_edges = sorted({*xs, *(x + photo_w for x in xs)})
        y_edges = sorted({*ys, *(y + photo_h for y in ys)})

        for xe in x_edges:
            if origin_y - tick_gap - tick_len >= 0:
                draw.line([(xe, origin_y - tick_gap - tick_len), (xe, origin_y - tick_gap)], fill=(140, 140, 140), width=2)
            if origin_y + grid_h + tick_gap + tick_len <= sheet_h:
                draw.line(
                    [(xe, origin_y + grid_h + tick_gap), (xe, origin_y + grid_h + tick_gap + tick_len)],
                    fill=(140, 140, 140),
                    width=2,
                )

        for ye in y_edges:
            if origin_x - tick_gap - tick_len >= 0:
                draw.line([(origin_x - tick_gap - tick_len, ye), (origin_x - tick_gap, ye)], fill=(140, 140, 140), width=2)
            if origin_x + grid_w + tick_gap + tick_len <= sheet_w:
                draw.line(
                    [(origin_x + grid_w + tick_gap, ye), (origin_x + grid_w + tick_gap + tick_len, ye)],
                    fill=(140, 140, 140),
                    width=2,
                )

    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description="Arrange ID photos onto a print grid at a specified DPI.")
    parser.add_argument("input_image", type=Path, help="Path to source portrait image")
    parser.add_argument("-o", "--output", type=Path, default=Path("output_grid.jpg"), help="Output file path (.jpg or .png)")
    parser.add_argument("--sheet", type=str, default="4x6in", help="Print sheet size (default: 4x6in; supports 5x7in, a4, 10x15cm, etc.)")
    parser.add_argument("--photo", type=str, default="4x6cm", help="Single photo size (default: 4x6cm; supports 3x4cm, 3.5x4.5cm, 2x2in, etc.)")
    parser.add_argument("--dpi", type=int, default=600, help="Target DPI resolution (default: 600)")
    parser.add_argument("--gap-mm", type=float, default=1.7, help="Gap between photos in mm (default: 1.7)")
    parser.add_argument("--min-margin-mm", type=float, default=3.0, help="Minimum outer margin in mm (default: 3.0)")
    parser.add_argument("--quality", type=int, default=100, help="JPEG quality 1-100 (default: 100)")
    parser.add_argument("--no-subsampling", action="store_true", help="Use 4:4:4 chroma subsampling for JPEG")
    parser.add_argument("--png-compress", type=int, default=6, help="PNG compression level 0-9 (default: 6)")
    parser.add_argument("--no-guides", action="store_true", help="Disable cut borders and crop marks")

    args = parser.parse_args()
    canvas = build_grid(
        input_path=args.input_image,
        sheet_raw=args.sheet,
        photo_raw=args.photo,
        dpi=args.dpi,
        gap_mm=args.gap_mm,
        margin_min_mm=args.min_margin_mm,
        draw_guides=not args.no_guides,
    )

    ext = args.output.suffix.lower()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    if ext == ".png":
        canvas.save(
            args.output,
            format="PNG",
            dpi=(args.dpi, args.dpi),
            compress_level=max(0, min(9, args.png_compress)),
        )
    elif ext in {".jpg", ".jpeg"}:
        subsampling = 0 if args.no_subsampling else "4:2:0"
        canvas.save(
            args.output,
            format="JPEG",
            dpi=(args.dpi, args.dpi),
            quality=max(1, min(100, args.quality)),
            subsampling=subsampling,
        )
    else:
        raise ValueError(f"Unsupported output extension '{ext}'. Use .jpg, .jpeg, or .png.")

    print(f"Saved {args.output} ({canvas.size[0]}x{canvas.size[1]} px @ {args.dpi} DPI)")


if __name__ == "__main__":
    main()
