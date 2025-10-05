README
======

Mục đích
--------
Script `main.py` trong repository này mục đích là trích xuất 3 trường hành chính (province/district/ward) từ địa chỉ thô tiếng Việt và cung cấp chế độ debug để thu đầu vào thất bại (`fail_debug.txt`).

Yêu cầu
-------
- Windows (PowerShell) hoặc bất kỳ môi trường có Python 3.8+
- (Tùy chọn nhưng khuyến nghị) `rapidfuzz` để tăng tốc và cải thiện chất lượng fuzzy matching.

Cách thiết lập (PowerShell)
---------------------------
1. Tạo virtual environment (khuyến nghị):

```powershell
# Ở thư mục dự án
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Cài dependencies (chứa tùy chọn `rapidfuzz`):

```powershell
pip install -r requirements.txt
```

Lưu ý: nếu bạn không muốn cài `rapidfuzz`, vẫn có thể chạy script — chương trình sẽ dùng fallback (difflib).

Cấu trúc dữ liệu
-----------------
Dự án mong đợi các dữ liệu đã được chuẩn bị sẵn trong thư mục `data/` như sau:

- `data/json/public.json` – bộ dữ liệu gốc (labelled) được dùng để xây mapping
- `data/txt/provinces.txt` – danh sách province (mỗi dòng 1 tỉnh/TP)
- `data/txt/districts.txt` – danh sách district
- `data/txt/wards.txt` – danh sách ward

Cách chạy
---------
- Chạy toàn bộ dataset và tạo file debug `fail_debug.txt` (có thể tốn thời gian):

```powershell
py -3 main.py --debug
```

- Chạy giới hạn N record (dùng để test nhanh):

```powershell
py -3 main.py --debug --limit 200
```

- Chỉ chạy parser trên 1 dòng mẫu (ví dụ test nhanh bằng PowerShell):

```powershell
py -3 - <<'PY'
import main
provinces = main.read_list(main.PROV_TXT)
districts = main.read_list(main.DIST_TXT)
wards = main.read_list(main.WARD_TXT)
maps = main.build_mappings_from_json(main.JSON_PATH)
print(main.parse_address('59/12 Ng-B-Khiêm, Đa Kao Quận 1, TP. Hồ Chí Minh', provinces, districts, wards, mappings=maps))
PY
```

(Thay `py -3 - <<'PY'` bằng lệnh phù hợp nếu bạn dùng shell khác.)

Kết quả và debug
-----------------
- Nếu chạy với `--debug`, chương trình sẽ sinh `fail_debug.txt` chứa các bản ghi không khớp (gold vs parsed) cùng các candidate để phân tích.
- Xem `fail_debug.txt` để biết lỗi hay pattern nào phải sửa tiếp.

Tối ưu hoá và gợi ý
-------------------
- Cài `rapidfuzz` để cải thiện hiệu năng/độ chính xác khi fuzzy matching (đã để là tùy chọn trong `requirements.txt`).
- Để tăng tốc, chạy với `--limit` khi phát triển.
- Nếu muốn kết quả tốt nhất, đảm bảo file `data/json/public.json` có nhiều ví dụ đại diện cho vùng địa lý bạn xử lý.

Khắc phục lỗi thường gặp
------------------------
- Lỗi Unicode: đảm bảo terminal và file mở ở encoding UTF-8.
- Nếu thiếu Python 3 trên PATH: dùng `py -3` hoặc chỉ đường dẫn tới Python executable.
- Nếu script crash vì thiếu file dữ liệu, kiểm tra đường dẫn `data/`.

Liên hệ Mr. Khoa (SĐT: 0913481453 - email: nguye)
-------
Nếu cần tôi có thể:
- Chạy một lượt debug (200 records) và trả về top-failure patterns để sửa tiếp.
- Thực hiện sửa code cụ thể cho các pattern lỗi bạn quan tâm.

Cảm ơn — bắt đầu bằng việc chạy lệnh `py -3 main.py --debug --limit 200` để lấy `fail_debug.txt` và gửi lại cho tôi nếu bạn muốn tôi phân tích tiếp.
