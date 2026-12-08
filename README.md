# id-photo-grid

Công cụ sắp xếp ảnh thẻ (hộ chiếu, visa, CCCD...) lên lưới khổ giấy in với mật độ điểm ảnh tùy chỉnh (mặc định **600 DPI**), hỗ trợ **CLI**, **Backend REST API (FastAPI)** và **Web UI**.

## Cài đặt

```bash
make install
```

Hoặc cài thủ công:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Web UI & Backend API

Khởi động server (mặc định `http://127.0.0.1:8000`):

```bash
# Chạy chế độ phát triển (auto-reload)
make dev

# Hoặc chạy thông thường
make serve HOST=0.0.0.0 PORT=8000
```

Sau khi chạy server:
- **Web UI**: mở `http://127.0.0.1:8000` (kéo thả / dán ảnh `Ctrl+V`, chọn preset, xem trước và tải xuống).
- **Swagger / OpenAPI Docs**: mở `http://127.0.0.1:8000/docs`.

### Các endpoint chính

- `GET /api/health` — Kiểm tra trạng thái server (`{"status": "ok"}`).
- `GET /api/presets` — Lấy danh sách khổ giấy, khổ ảnh thẻ, preset nhanh và cấu hình mặc định.
- `GET /api/layout` — Tính toán trước số hàng/cột và kích thước pixel (`sheet`, `photo`, `dpi`, `gap_mm`, `min_margin_mm`).
- `POST /api/grid` — Upload ảnh (`multipart/form-data`) và trả về file ảnh lưới (JPEG hoặc PNG).

Ví dụ gọi API bằng `curl`:

```bash
curl -X POST http://127.0.0.1:8000/api/grid \
  -F "file=@input.jpg" \
  -F "sheet=4x6in" \
  -F "photo=4x6cm" \
  -F "dpi=600" \
  -F "format=jpg" \
  -F "no_subsampling=true" \
  -o output_grid.jpg
```

## Sử dụng CLI

```bash
# Mặc định: giấy 4x6 inch, ảnh 4x6 cm, 600 DPI, JPEG quality 100
python id_photo_grid.py input.jpg -o output_grid.jpg --no-subsampling

# Xuất file PNG không nén mất dữ liệu
python id_photo_grid.py input.jpg -o output_grid.png

# Tùy chỉnh khổ giấy và kích thước ảnh (hỗ trợ cm, in, mm, a4, a5, 4x6in, 5x7in)
python id_photo_grid.py input.jpg -o output_3x4.jpg --sheet 5x7in --photo 3x4cm --dpi 600
```

Hoặc dùng nhanh qua `Makefile`:

```bash
make jpg INPUT=input.jpg
make png INPUT=input.jpg
make 3x4 INPUT=input.jpg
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

## Kiểm thử (Tests)

```bash
make install-dev
make test
```

## Chạy bằng Podman & Tự khởi động cùng server (Systemd Quadlet)

Project cung cấp [Dockerfile](Dockerfile) (chạy với user không quyền `appuser` UID `10001`, hỗ trợ cả `podman` và `docker`) cùng file cấu hình Podman Quadlet tại [deploy/id-photo-grid.container](deploy/id-photo-grid.container) với chế độ cô lập (`ReadOnly=true`, `Tmpfs=/tmp`, `DropCapability=ALL`, `NoNewPrivileges=true`, giới hạn RAM/PID, tự restart khi healthcheck lỗi).

### 1. Kiểm tra port trống trước khi gán

Trước khi chạy container hoặc cài service, kiểm tra port còn trống trên cả host socket, container hiện có và các file Quadlet:

```bash
# Kiểm tra port cụ thể (thoát 0 nếu trống, 1 nếu trùng + gợi ý port kế tiếp)
make check-port PORT=8000

# Tìm nhanh port trống đầu tiên từ 8000 trở lên
make find-port PORT=8000
```

### 2. Build image & chạy container cô lập

```bash
# Build image (mặc định localhost/id-photo-grid:latest)
make container-build

# Chạy container độc lập (tự động kiểm tra port trước khi chạy; dùng PORT=auto để tự chọn port trống)
make container-run
make container-run PORT=auto

# Dừng và xóa container
make container-stop
```

### 3. Cài đặt thành systemd service (tự chạy khi server khởi động)

**Cách A — Rootless service (khuyến nghị):**

```bash
make container-build
make service-install          # Kiểm tra PORT=8000 rồi cài service (hoặc dùng PORT=auto / PORT=8080)

# Bật linger để service tự khởi động cùng server mà không cần đăng nhập
loginctl enable-linger "$USER"
```

Kiểm tra trạng thái, xem log, hoặc gỡ service:

```bash
make service-status
make service-logs
make service-uninstall
```

**Cách B — System-wide (rootful) service:**

```bash
sudo podman build -t localhost/id-photo-grid:latest .
sudo cp deploy/id-photo-grid.container /etc/containers/systemd/id-photo-grid.container
sudo systemctl daemon-reload
sudo systemctl restart id-photo-grid.service
```

> **Lưu ý mạng**: File `deploy/id-photo-grid.container` mặc định cấu hình `PublishPort=127.0.0.1:8000:8000` (phù hợp đặt sau reverse proxy như Nginx/Caddy/Traefik). Nếu muốn mở trực tiếp ra mạng LAN/public, hãy đổi thành `PublishPort=0.0.0.0:8000:8000` hoặc truyền `make container-run PUBLISH_HOST=0.0.0.0`.

