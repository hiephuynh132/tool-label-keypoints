# Tool Label Keypoints (COCO WholeBody 133)

## Thêm lại điểm (cập nhật 2026-12-17)

1. Mở frame cần sửa, nhập **ID điểm 1–133** ở thanh công cụ.
2. Bấm **Thêm lại điểm**, sau đó click vị trí cần đặt trên ảnh.
3. Nếu ID đã có (`confidence > 0`), tool báo trùng và không tạo/ghi đè điểm, kể cả khi điểm bị ẩn bởi filter.
4. Chỉ ID bị xóa/mất (`confidence <= 0`) được khôi phục; confidence mới là 1. Số lượng slot vẫn giữ 133.
5. Bấm **Hủy thêm điểm** hoặc `Esc` để hủy. Có thể `Ctrl+Z/Y` để undo/redo, rồi bấm **Lưu** để lưu kết quả.

Kiểm tra trùng theo **ID keypoint**. Hai khớp khác ID có thể trùng vị trí do che khuất; tool không chặn trường hợp này.

Bản trong `github/tool-label-keypoints` tự dùng lại `total_data_labeled` của thư mục tool cũ nếu chưa có dữ liệu tại checkout. Có thể đặt biến môi trường `VSL_LABEL_DATA_ROOT` trỏ tới thư mục chứa `total_data_labeled`. Luồng chọn thư mục lưu nhãn mới trong `<thư mục dữ liệu>_labeled` cùng cấp.

Web tool để xem/chỉnh sửa keypoints COCO 133 trên ảnh hoặc video frame, rồi lưu lại JSON + ảnh đã dùng.

## Luồng label theo thư mục

1. Bấm **Chọn thư mục dữ liệu…** để mở hộp chọn thư mục trên máy chạy tool; hoặc nhập/dán đường dẫn. Tool tự nạp sau khi ngừng nhập 0,8 giây, khi rời ô nhập hoặc nhấn Enter; không cần nút nạp riêng.
2. Chọn thư mục có `label/image`, có các thư mục video `<video>/keypoints_coco133` + `<video>/images`, hoặc một video có `keypoints_coco133/images`.
3. Tool tự tạo thư mục **`<thư mục dữ liệu>_labeled` cùng cấp**, gồm `label` và `image`. Mở lại cùng nguồn sẽ tiếp tục dùng thư mục kết quả đó; nhãn nguồn được giữ nguyên.
4. Mỗi video mặc định tick khoảng **20%–80%** của danh sách frame đã sắp xếp, mở ở đầu khoảng. Ví dụ 100 frame: index **20–79** (index bắt đầu từ 0). Phím A/D di chuyển trong khoảng này. Có thể sửa khoảng hoặc bỏ tick để di chuyển toàn bộ video.
5. Chỉnh điểm rồi bấm **Lưu ảnh hiện tại** hoặc **Lưu các ảnh đã chọn**.

Khi mở lại trang, tool tự khôi phục phiên làm việc trong cùng trình duyệt: nguồn dữ liệu, nơi lưu, video/frame, khoảng index, các frame đã tick, Auto Save, bộ lọc, tùy chọn hiển thị và vị trí/zoom ảnh. Lần đầu mở, tool chờ chọn thư mục. Chỉnh sửa keypoint cần bấm Lưu hoặc bật Auto Save; trạng thái phiên không thay thế lưu nhãn.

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

## Product tour trong giao diện

Tour hướng dẫn tự mở một lần ở lần truy cập đầu tiên. Có thể mở lại bất kỳ lúc nào bằng nút **? Hướng dẫn sử dụng** ở đầu thanh bên trái.

Tour gồm 7 bước: chọn thư mục dữ liệu, chọn frame, chỉnh keypoint, dùng bộ lọc hiển thị, đối chiếu ảnh mẫu, chọn thư mục output, và lưu nhãn. Dùng các nút **Trước / Tiếp / Bỏ qua**, hoặc các phím `← / → / Enter / Esc`.

Trạng thái đã xem được lưu trong trình duyệt bằng localStorage key `kp_editor_product_tour_seen_v1`; tour không cần thư viện JavaScript ngoài.

## 3) Cấu trúc dữ liệu hỗ trợ

Chọn một thư mục dữ liệu theo một trong các cấu trúc:

- `<data>/<id>/keypoints_coco133` và `<data>/<id>/images`.
- `<data>/keypoints_coco133` và `<data>/images` cho một video.
- `<data>/label` và `<data>/image` cho bộ nhãn cần rà soát.

Ảnh và JSON cần khớp tên frame, ví dụ `D0001B_1.png` và `D0001B_1_keypoints_coco133.json`.

## 4) Quy trình sử dụng nhanh (user flow)

### [BẮT BUỘC] Bước 1: Chọn nguồn dữ liệu
- Chọn hoặc nhập thư mục dữ liệu. Tool tự nạp danh sách ID và frame; sau đó chọn video bên trái.

### [BẮT BUỘC] Bước 2: Chọn ảnh để chỉnh
- Click tên ảnh trong danh sách.

### [BẮT BUỘC] Bước 3: Chỉnh keypoints
- Kéo thả point để chỉnh.
- `Shift + Click` đặt point đang chọn vào vị trí click.
- `Backspace` xóa point đang chọn.

### [BẮT BUỘC] Bước 4: Chọn thư mục output
- Tool tự tạo `<thư mục dữ liệu>_labeled` cùng cấp. Có thể đổi `outputDir` nếu cần.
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

Bấm **Phím tắt (hotkey)** ngay dưới **Hướng dẫn sử dụng** để mở/thu danh sách phím tắt.

- `A / D`: ảnh trước / sau
- `Shift + A / Shift + D`: id(run) trước / sau
  - Trước khi đổi id sẽ autosave theo logic `Lưu các ảnh đã chọn`
  - Sau khi đổi id sẽ nhảy tới `rangeStartIdx` (nếu dùng range)
- `Tab / Shift+Tab`: keypoint tiếp / trước
- `B`: bật/tắt skeleton
- `K`: bật/tắt ID
- `M`: đổi filter (`all/body/face/left_hand/right_hand`)
- `R`: bật/tắt panel ảnh mẫu nổi
- `Z / Shift+Z`: zoom in / out
- `F`: fit
- `Ctrl+Z / Ctrl+Y`: undo / redo
- `Backspace`: xóa keypoint đang chọn
- `Home / End`: ảnh đầu / cuối

## 7) Ảnh mẫu tham chiếu (bubble bên phải)

- Bubble có thể kéo.
- `◀ / ▶` đổi ảnh mẫu (`left_hand/right_hand/body/face/feet`).
- Có thể resize panel ảnh mẫu ở 2 góc dưới.

Các file ảnh mẫu nên đặt cạnh `edit_keypoints_app.py`:
- `left_hand.jpg`, `right_hand.jpg`, `body.jpg`, `face.jpg`, `feet.jpg`

## 8) Dữ liệu được nhớ lại sau khi reload

Tool nhớ thư mục dữ liệu/nơi lưu, video/frame, frame đã tick, khoảng index, Auto Save, bộ lọc và tùy chọn hiển thị, ảnh tham chiếu, vị trí/zoom ảnh trong cùng trình duyệt. Nhãn cần được lưu bằng nút Lưu hoặc Auto Save.

## 9) Troubleshooting

1) Không nạp được dữ liệu hoặc thiếu ảnh khi lưu:
- Kiểm tra cấu trúc thư mục ở trên và tên ảnh khớp JSON.
- Chọn các frame cần lưu bằng checkbox hoặc khoảng index.

2) Đổi code xong chưa thấy cập nhật:
- Restart server `python edit_keypoints_app.py` và tải lại trang.
