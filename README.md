# id-photo-grid

CLI tool sắp xếp ảnh thẻ (hộ chiếu, visa, CCCD...) lên lưới khổ giấy in với mật độ điểm ảnh tùy chỉnh (mặc định **600 DPI**).

## Cài đặt

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Sử dụng

```bash
# Mặc định: giấy 4x6 inch, ảnh 4x6 cm, 600 DPI, JPEG quality 100
python id_photo_grid.py input.jpg -o output_grid.jpg --no-subsampling

# Xuất file PNG không nén mất dữ liệu
python id_photo_grid.py input.jpg -o output_grid.png

# Tùy chỉnh khổ giấy và kích thước ảnh (hỗ trợ cm, in, mm, a4, a5, 4x6in, 5x7in)
python id_photo_grid.py input.jpg -o output_3x4.jpg --sheet 5x7in --photo 3x4cm --dpi 600
```

## Tham số chính

| Tham số | Mặc định | Mô tả |
| :--- | :--- | :--- |
| `--sheet` | `4x6in` | Khổ giấy in (`4x6in`, `5x7in`, `a4`, `a5`, `10x15cm`...) |
| `--photo` | `4x6cm` | Kích thước từng ảnh (`4x6cm`, `3x4cm`, `3.5x4.5cm`, `2x2in`...) |
| `--dpi` | `600` | Độ phân giải bản in (DPI) |
| `--quality` | `100` | Chất lượng nén JPEG (`1`–`100`) |
| `--no-subsampling` | `False` | Bật chroma `4:4:4` cho JPEG để giữ sắc nét màu viền |
| `--png-compress` | `6` | Mức nén lossless cho PNG (`0`–`9`) |
| `--gap-mm` | `1.7` | Khoảng hở giữa các ảnh (mm) |
| `--min-margin-mm` | `3.0` | Lề tối thiểu xung quanh trang in (mm) |
| `--no-guides` | `False` | Tắt viền mảnh và vạch căn cắt (crop marks) |
