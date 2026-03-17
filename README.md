# Tool Label Keypoints (COCO WholeBody 133)

Web tool để xem/chỉnh sửa keypoints COCO 133 trên ảnh hoặc video frame, rồi lưu lại JSON + ảnh đã dùng.

## 1) Cài đặt

### [BẮT BUỘC] Python
- Khuyên dùng Python 3.10+.

### [BẮT BUỘC] Cài thư viện
```bash
pip install flask pillow
```

### [BẮT BUỘC nếu dùng video .mp4] OpenCV
```bash
pip install opencv-python
```

## 2) Chạy ứng dụng

### [BẮT BUỘC] Chạy server
```bash
python edit_keypoints_app.py
```

Mở trình duyệt tại:
- `http://127.0.0.1:5050`

## 3) Cấu trúc dữ liệu hỗ trợ

## A. Run mode (mặc định)
Tool đọc từ:
- `data/outputs_json/<run>/keypoints_coco133`
- `data/images`

## B. Custom mode (nhập path trên UI)
### [BẮT BUỘC] `JSON` là parent folder
Ví dụ:
- `D:\...\outputs_json`

Tool tự suy ra keypoints theo run/id:
- `<jsonPath>/<id>/keypoints_coco133`

### `Ảnh` là optional
1) Để trống: dùng ảnh từ
- `<jsonPath>/<id>/images`

2) Nhập folder ảnh/video:
- Nếu có file `<imagePath>/<id>.mp4` thì dùng video theo frame
- Nếu không có mp4 thì fallback ảnh tĩnh `<imagePath>/<id>/...`

3) Nhập mp4 trực tiếp hoặc template:
- `D:/videos/D0001B.mp4`
- `D:/videos/<id>.mp4`

## 4) Quy trình sử dụng nhanh (user flow)

### [BẮT BUỘC] Bước 1: Chọn nguồn dữ liệu
- Run mode: chọn `Run` ở dropdown bên trái.
- Custom mode: nhập `JSON` (bắt buộc), `Ảnh` (optional), bấm `Tải`.

### [BẮT BUỘC] Bước 2: Chọn ảnh để chỉnh
- Click tên ảnh trong danh sách.

### [BẮT BUỘC] Bước 3: Chỉnh keypoints
- Kéo thả point để chỉnh.
- `Shift + Click` đặt point đang chọn vào vị trí click.
- `Backspace` xóa point đang chọn.

### [BẮT BUỘC] Bước 4: Chọn thư mục output
- Điền `outputDir` (đường dẫn tuyệt đối).
- Tool sẽ tạo:
  - `outputDir/label` (JSON)
  - `outputDir/image` (ảnh tương ứng)

### [BẮT BUỘC] Bước 5: Lưu
- `Lưu ảnh hiện tại` (`btnSave`) -> lưu 1 ảnh đang mở.
- `Lưu các ảnh đã chọn` (`btnSaveSelected`) -> lưu batch theo checkbox/range.

## 5) Chọn batch bằng index range

Ngay dưới `Chọn hết / Bỏ chọn hết` có:
- `Chọn theo khoảng index` (`useIndexRange`)
- `rangeStartIdx`, `rangeEndIdx`

Khi bật `useIndexRange`:
- Tool tự tick ảnh trong khoảng index.
- Tool tự nhảy tới ảnh `rangeStartIdx`.
- Khi đổi run/id mới, range tiếp tục được áp lại.

## 6) Hotkeys

- `A / D`: ảnh trước / sau
- `Shift + A / Shift + D`: id(run) trước / sau
  - Trước khi đổi id sẽ autosave theo logic `Lưu các ảnh đã chọn`
  - Sau khi đổi id sẽ nhảy tới `rangeStartIdx` (nếu dùng range)
- `Tab / Shift+Tab`: keypoint tiếp / trước
- `B`: bật/tắt skeleton
- `K`: bật/tắt ID
- `M`: đổi filter (`all/body/face/hand`)
- `R`: bật/tắt panel ảnh mẫu nổi
- `Z / Shift+Z`: zoom in / out
- `F`: fit
- `Ctrl+Z / Ctrl+Y`: undo / redo
- `Backspace`: xóa keypoint đang chọn
- `Home / End`: ảnh đầu / cuối

## 7) Ảnh mẫu tham chiếu (bubble bên phải)

- Bubble có thể kéo.
- `◀ / ▶` đổi ảnh mẫu (`hand/body/face/feet`).
- Có thể resize panel ảnh mẫu ở 2 góc dưới.

Các file ảnh mẫu nên đặt cạnh `edit_keypoints_app.py`:
- `hand.jpg`, `body.jpg`, `face.jpg`, `feet.jpg`

## 8) Dữ liệu được nhớ lại sau khi reload

Tool lưu qua localStorage:
- `jsonPath`
- `imagePath`
- `outputDir`
- nguồn đang dùng (run/custom)
- ảnh mẫu và kích thước panel mẫu

## 9) Ghi chú quan trọng về video frame index

Khi dùng mp4, tool map frame từ hậu tố index trong tên ảnh/keypoint (vd `_123`).
Có auto-detect offset:
- Nếu keypoints có index bắt đầu từ `0` -> offset `0`
- Nếu không có `0` nhưng bắt đầu từ `1` -> offset `-1` (tức `_1` -> frame 0)

## 10) Troubleshooting

1) Bấm lưu chỉ ra JSON, không có ảnh
- Kiểm tra `imagePath`/video path đúng chưa.
- Kiểm tra file ảnh hoặc `<id>.mp4` có tồn tại.
- Với custom batch, đảm bảo có ảnh được chọn (checkbox/range).

2) Video không hiện frame
- Cài `opencv-python`.
- Kiểm tra tên `id` khớp file `<id>.mp4`.

3) Đổi code xong chưa thấy cập nhật
- Restart server `python edit_keypoints_app.py`.
