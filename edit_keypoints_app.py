#!/usr/bin/env python3
"""
Tool chỉnh sửa keypoints COCO 133: load keypoints từ folder, hiển thị lên ảnh, sửa và Save vào folder mới.
Chạy: python edit_keypoints_app.py
Mở: http://127.0.0.1:5050
"""
import json
import os
import re
import shutil
from io import BytesIO
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

# Thư mục gốc (path tuyệt đối)
APP_BASE = os.path.abspath(Path(__file__).parent)
# Cấu hình VSL hiện tại. Manifest chỉ chứa video B + không hậu tố đã qua kiểm tra.
VSL_MANIFEST_PATH = os.path.join(APP_BASE, "usable_keypoint_labeled_videos.json")
VSL_DATA_ROOT = os.environ.get("VSL_LABEL_DATA_ROOT", APP_BASE)
# The GitHub checkout reuses the existing annotation data without copying it.
LEGACY_DATA_ROOT = r"D:\H\6Master\1.HKI\3.DoAnMonHoc\9.LabelKeypoint\tool-label-keypoints"
if (not os.path.isdir(os.path.join(VSL_DATA_ROOT, "total_data_labeled"))
        and "VSL_LABEL_DATA_ROOT" not in os.environ
        and os.path.isdir(os.path.join(LEGACY_DATA_ROOT, "total_data_labeled"))):
    VSL_DATA_ROOT = LEGACY_DATA_ROOT
VSL_LABEL_DIR = os.path.join(VSL_DATA_ROOT, "total_data_labeled", "label")
VSL_IMAGE_DIR = os.path.join(VSL_DATA_ROOT, "total_data_labeled", "image")
VSL_VIDEO_ROOT = r"D:\H\6Master\1.HKI\3.DoAnMonHoc\1.Data\signlanguage_data"

# Prediction root cũ vẫn được giữ cho custom mode hoặc mở rộng tập nhãn.
OUTPUTS_JSON_BASE = (
    r"D:\H\6Master\1.HKI\3.DoAnMonHoc\6.Mediapipe"
    r"\data_processed\final_results\outputs_json"
)
IMAGES_DIR = VSL_IMAGE_DIR

# Lưu nhãn rà soát sang thư mục riêng để không ghi đè 599 nhãn gốc.
DEFAULT_OUTPUT_ABSOLUTE = os.path.join(APP_BASE, "vsl_keypoints_reverified")
# Ảnh tham chiếu đối chiếu keypoints (bên cạnh canvas)
REFERENCE_IMAGE_NAME = "left_hand.jpg"
OUTPUT_SUBDIR_IMAGE = "image"
OUTPUT_SUBDIR_LABEL = "label"
KEYPOINTS_SUFFIX = "_keypoints_coco133.json"

app = Flask(__name__, static_folder=None)


def _load_vsl_manifest():
    """Đọc manifest VSL hiện tại và lập chỉ mục theo video_id."""
    if not os.path.isfile(VSL_MANIFEST_PATH):
        return {}, f"VSL manifest not found: {VSL_MANIFEST_PATH}"
    try:
        with open(VSL_MANIFEST_PATH, "r", encoding="utf-8") as f:
            payload = json.load(f)
        rows = payload.get("usable_videos") or []
        index = {
            str(row["video_id"]): row
            for row in rows
            if isinstance(row, dict) and row.get("video_id")
        }
        return index, None
    except Exception as exc:
        return {}, f"Cannot read VSL manifest: {exc}"


def _vsl_run_details(row):
    return {
        "video_id": row.get("video_id"),
        "word": row.get("word"),
        "signer_id": row.get("signer_id"),
        "region": row.get("region"),
        "labeled_frame_count": row.get("labeled_frame_count", 0),
        "corrected_frame_count": row.get("corrected_frame_count", 0),
        "source_video_path": row.get("source_video_path"),
        "benchmark_role": row.get("benchmark_role"),
    }


@app.after_request
def _disable_api_cache(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
    return resp


def get_run_dirs(run):
    """Trả về label/image của VSL hiện tại; fallback về prediction root cũ."""
    manifest, _ = _load_vsl_manifest()
    if run in manifest:
        return VSL_LABEL_DIR, VSL_IMAGE_DIR
    base = os.path.join(OUTPUTS_JSON_BASE, run)
    return (
        os.path.join(base, "keypoints_coco133"),
        IMAGES_DIR,
    )


def image_id_to_keypoints_base(image_id: str) -> str:
    """Ảnh và keypoints đồng bộ cùng index: D0001B_0.jpg <-> D0001B_0_keypoints_coco133.json."""
    return image_id.rsplit(".", 1)[0] if "." in image_id else image_id


def _resolve_custom_dirs(json_parent: str, image_parent: str, run: str):
    """Suy ra keypoints_dir/images_dir/video_path từ json parent + run.

    - keypoints_dir: <json_parent>/<run>/keypoints_coco133
    - image_parent:
      + nếu chứa '<id>' -> thay bằng run (hỗ trợ cả folder và file), ví dụ: D:/videos/<id>.mp4
      + nếu kết thúc .mp4 -> dùng trực tiếp
      + nếu có giá trị nhưng không .mp4 -> ưu tiên video theo format <image_parent>/<run>.mp4
      + nếu rỗng -> dùng ảnh folder mặc định <json_parent>/<run>/images
    """
    json_parent = (json_parent or "").strip()
    image_parent = (image_parent or "").strip()
    run = (run or "").strip()
    if not json_parent:
        return None, None, None, "Thiếu json_parent"
    if not run:
        return None, None, None, "Thiếu run (id)"
    keypoints_dir = os.path.join(json_parent, run, "keypoints_coco133")
    flat_label = os.path.join(json_parent, "label")
    single_run = os.path.join(json_parent, "keypoints_coco133")
    if os.path.isdir(flat_label):
        return os.path.abspath(flat_label), os.path.abspath(os.path.join(json_parent, "image")), "", None
    if os.path.isdir(single_run):
        keypoints_dir = single_run
    video_path = ""
    images_dir = ""
    if image_parent:
        lowered = image_parent.lower()
        if "<id>" in image_parent:
            resolved = image_parent.replace("<id>", run)
            if resolved.lower().endswith(".mp4"):
                video_path = resolved
            else:
                images_dir = resolved
        elif lowered.endswith(".mp4"):
            video_path = image_parent
        else:
            # Theo yêu cầu: imagePath + <id>.mp4 (không có folder con <id>)
            candidate_video = os.path.join(image_parent, f"{run}.mp4")
            if os.path.isfile(candidate_video):
                video_path = candidate_video
            else:
                # fallback cho mode ảnh thư mục nếu người dùng vẫn muốn dùng ảnh tĩnh
                images_dir = os.path.join(image_parent, run)
    else:
        images_dir = os.path.join(json_parent, "images") if os.path.isdir(single_run) else os.path.join(json_parent, run, "images")
    return (
        os.path.abspath(keypoints_dir),
        os.path.abspath(images_dir) if images_dir else "",
        os.path.abspath(video_path) if video_path else "",
        None,
    )


def _extract_frame_index(image_id: str):
    base = image_id.rsplit(".", 1)[0]
    m = re.search(r"_(\d+)$", base)
    if not m:
        return None
    return int(m.group(1))


def _infer_frame_offset_from_keypoints_dir(keypoints_dir: str) -> int:
    """Suy luận offset frame từ tập keypoint.

    Quy ước:
    - nếu keypoint bắt đầu từ *_1_... (không có *_0_...) => frame_offset = -1
    - còn lại => frame_offset = 0
    """
    if not keypoints_dir or not os.path.isdir(keypoints_dir):
        return 0
    suffix = "_keypoints_coco133.json"
    min_idx = None
    has_zero = False
    for name in os.listdir(keypoints_dir):
        if not name.endswith(suffix):
            continue
        base = name[:-len(suffix)] + ".jpg"
        idx = _extract_frame_index(base)
        if idx is None:
            continue
        if idx == 0:
            has_zero = True
            break
        if min_idx is None or idx < min_idx:
            min_idx = idx
    if has_zero:
        return 0
    if min_idx == 1:
        return -1
    return 0


def _resolve_video_frame_index(image_id: str, keypoints_dir: str):
    idx = _extract_frame_index(image_id)
    if idx is None:
        return None
    return idx + _infer_frame_offset_from_keypoints_dir(keypoints_dir)


def _list_images_from_keypoints_dir(keypoints_dir: str):
    files = []
    if not keypoints_dir or not os.path.isdir(keypoints_dir):
        return files
    suffix = "_keypoints_coco133.json"
    for name in os.listdir(keypoints_dir):
        if not name.endswith(suffix):
            continue
        base = name[:-len(suffix)]
        files.append(base + ".jpg")

    def _sort_key(x: str):
        idx = _extract_frame_index(x)
        if idx is None:
            return (1, x)
        return (0, idx)
    return sorted(files, key=_sort_key)


def _extract_run_from_label_filename(name: str) -> str:
    if not name.endswith(KEYPOINTS_SUFFIX):
        return ""
    base = name[:-len(KEYPOINTS_SUFFIX)]
    if "_" not in base:
        return ""
    return base.split("_", 1)[0].strip()


def _count_processed_images_by_run(output_dir: str):
    processed = {}
    label_dir = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL)
    if not os.path.isdir(label_dir):
        return processed
    for name in os.listdir(label_dir):
        run = _extract_run_from_label_filename(name)
        if not run:
            continue
        processed[run] = processed.get(run, 0) + 1
    return processed


def _is_image_filename(name: str) -> bool:
    return name.lower().endswith((".png", ".jpg", ".jpeg"))


def _count_total_images_by_run_default_image_dir():
    totals = {}
    manifest, _ = _load_vsl_manifest()
    runs = sorted(manifest)
    if not runs and os.path.isdir(OUTPUTS_JSON_BASE):
        for name in sorted(os.listdir(OUTPUTS_JSON_BASE)):
            path = os.path.join(OUTPUTS_JSON_BASE, name)
            if not os.path.isdir(path):
                continue
            kp_dir = os.path.join(path, "keypoints_coco133")
            if os.path.isdir(kp_dir):
                runs.append(name)
    if not os.path.isdir(IMAGES_DIR):
        for run in runs:
            totals[run] = 0
        return totals

    files = [f for f in os.listdir(IMAGES_DIR) if _is_image_filename(f)]
    for run in runs:
        prefix = run + "_"
        totals[run] = sum(1 for f in files if f.startswith(prefix))
    return totals


def _count_total_images_by_run_custom_image_parent(json_parent: str, image_parent: str):
    totals = {}
    json_parent = (json_parent or "").strip()
    image_parent = (image_parent or "").strip()
    if not json_parent or not os.path.isdir(json_parent):
        return totals

    runs = []
    for name in sorted(os.listdir(json_parent)):
        path = os.path.join(json_parent, name)
        if not os.path.isdir(path):
            continue
        kp_dir = os.path.join(path, "keypoints_coco133")
        if os.path.isdir(kp_dir):
            runs.append(name)

    for run in runs:
        keypoints_dir, images_dir, video_path, _ = _resolve_custom_dirs(json_parent, image_parent, run)
        if video_path and os.path.isfile(video_path):
            totals[run] = len(_list_images_from_keypoints_dir(keypoints_dir))
            continue
        if images_dir and os.path.isdir(images_dir):
            totals[run] = sum(1 for f in os.listdir(images_dir) if _is_image_filename(f))
            continue
        totals[run] = 0
    return totals


def _read_video_frame_jpeg(video_path: str, frame_index: int):
    try:
        import cv2
    except Exception as e:
        return None, f"OpenCV not available: {e}"
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return None, f"Cannot open video: {video_path}"
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame_index))
        ok, frame = cap.read()
        if not ok or frame is None:
            return None, f"Cannot read frame {frame_index} from video"
        ok, buf = cv2.imencode(".jpg", frame)
        if not ok:
            return None, "Cannot encode frame to jpg"
        return buf.tobytes(), None
    finally:
        cap.release()


def get_dirs():
    run = request.args.get("run")
    out = request.args.get("output_dir")
    if run:
        kp_dir, img_dir = get_run_dirs(run)
        return kp_dir, img_dir, out or DEFAULT_OUTPUT_ABSOLUTE
    kp = request.args.get("keypoints_dir")
    img = request.args.get("images_dir")
    if kp and img:
        return kp, img, out or DEFAULT_OUTPUT_ABSOLUTE
    kp_dir, img_dir = get_run_dirs("D0001B")
    return kp_dir, img_dir, DEFAULT_OUTPUT_ABSOLUTE


@app.route("/")
def index():
    return send_from_directory(Path(__file__).parent, "edit_keypoints.html")


@app.route("/api/reference_image")
def api_reference_image():
    """Ảnh tham chiếu để đối chiếu KP (COCO 133)."""
    requested = request.args.get("name", "").strip()
    filename = os.path.basename(requested) if requested else REFERENCE_IMAGE_NAME
    if filename.lower() == "hand.jpg":
        filename = "left_hand.jpg"
    path = os.path.join(APP_BASE, filename)
    if not os.path.isfile(path):
        return jsonify({"error": f"Reference image not found: {filename}"}), 404
    return send_from_directory(APP_BASE, filename)


@app.route("/api/runs")
def api_runs():
    """Liệt kê 16 video B + không hậu tố trong manifest VSL hiện tại."""
    manifest, manifest_error = _load_vsl_manifest()
    if manifest:
        runs = sorted(manifest)
        return jsonify({
            "runs": runs,
            "run_details": {run: _vsl_run_details(manifest[run]) for run in runs},
            "mode": "vsl_current",
            "manifest": VSL_MANIFEST_PATH,
            "labels": VSL_LABEL_DIR,
            "images": VSL_IMAGE_DIR,
            "output": DEFAULT_OUTPUT_ABSOLUTE,
        })
    if not os.path.isdir(OUTPUTS_JSON_BASE):
        return jsonify({"runs": [], "base": OUTPUTS_JSON_BASE, "error": manifest_error})
    runs = []
    for name in sorted(os.listdir(OUTPUTS_JSON_BASE)):
        path = os.path.join(OUTPUTS_JSON_BASE, name)
        if not os.path.isdir(path):
            continue
        kp_dir = os.path.join(path, "keypoints_coco133")
        if os.path.isdir(kp_dir):
            runs.append(name)
    return jsonify({"runs": runs, "base": OUTPUTS_JSON_BASE, "mode": "legacy_predictions", "error": manifest_error})


@app.route("/api/config")
def api_config():
    run = request.args.get("run")
    if run:
        kp_dir, img_dir = get_run_dirs(run)
        config = {
            "run": run,
            "keypoints_dir": os.path.abspath(kp_dir),
            "images_dir": os.path.abspath(img_dir),
            "output_dir": DEFAULT_OUTPUT_ABSOLUTE,
            "default_output_absolute": DEFAULT_OUTPUT_ABSOLUTE,
        }
        manifest, _ = _load_vsl_manifest()
        if run in manifest:
            config.update({
                "mode": "vsl_current",
                "vsl": _vsl_run_details(manifest[run]),
                "manifest_path": VSL_MANIFEST_PATH,
            })
        return jsonify(config)
    kp_dir, img_dir, out_dir = get_dirs()
    return jsonify({
        "keypoints_dir": kp_dir,
        "images_dir": img_dir,
        "output_dir": DEFAULT_OUTPUT_ABSOLUTE,
        "default_output_absolute": DEFAULT_OUTPUT_ABSOLUTE,
    })


@app.route("/api/images")
def api_images():
    run = request.args.get("run")
    _, images_dir, _ = get_dirs()
    if not images_dir or not os.path.isdir(images_dir):
        return jsonify({"error": f"Images dir not found: {images_dir}", "images": []}), 404
    files = [f for f in os.listdir(
        images_dir) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
    if run:
        prefix = run + "_"
        files = [f for f in files if f.startswith(prefix)]
    files = sorted(files, key=lambda x: (len(x), x))
    return jsonify({"images": files})


@app.route("/api/image/<path:filename>")
def api_image(filename):
    _, images_dir, _ = get_dirs()
    if not images_dir:
        return jsonify({"error": "Chọn run trước"}), 400
    return send_from_directory(images_dir, filename)


@app.route("/api/keypoints/<image_id>")
def api_get_keypoints(image_id):
    keypoints_dir, _, output_dir = get_dirs()
    # image_id và keypoints mặc định map cùng base name.
    kp_base = image_id_to_keypoints_base(image_id)
    json_name = f"{kp_base}_keypoints_coco133.json"
    output_dir = _normalize_output_dir(output_dir)
    output_path = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL, json_name)
    path = output_path if os.path.isfile(output_path) else os.path.join(keypoints_dir, json_name)
    if not os.path.isfile(path):
        return jsonify({"error": f"Keypoints file not found: {json_name}"}), 404
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return jsonify(data)


def _normalize_from_2d(keypoints_2d, img_w, img_h):
    """Tạo keypoints_normalized từ keypoints_2d và kích thước ảnh."""
    out = []
    for i in range(0, len(keypoints_2d), 3):
        x, y, c = keypoints_2d[i], keypoints_2d[i + 1], keypoints_2d[i + 2]
        if c <= 0 or img_w <= 0 or img_h <= 0:
            out.append([0.0, 0.0, float(c)])
        else:
            out.append([x / img_w, y / img_h, float(c)])
    return out


def _resolve_output_dir(keypoints_dir, body):
    """Folder lưu luôn trả về path tuyệt đối."""
    out_name = (body or {}).get("output_folder",
                                "").strip() or DEFAULT_OUTPUT_ABSOLUTE
    if os.path.isabs(out_name):
        return os.path.normpath(out_name)
    return os.path.abspath(os.path.join(APP_BASE, out_name))


def _normalize_output_dir(out_name: str) -> str:
    out_name = (out_name or "").strip()
    if not out_name:
        return DEFAULT_OUTPUT_ABSOLUTE
    if os.path.isabs(out_name):
        return os.path.normpath(out_name)
    return os.path.abspath(os.path.join(APP_BASE, out_name))


@app.route("/api/saved_from_output", methods=["POST"])
def api_saved_from_output():
    """Trả về ảnh/id đã có label trong output_dir/label."""
    body = request.get_json() or {}
    output_dir = _normalize_output_dir(
        body.get("output_dir", "").strip()
        or body.get("output_folder", "").strip()
        or DEFAULT_OUTPUT_ABSOLUTE
    )
    label_dir = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL)
    image_ids = body.get("image_ids") or []
    image_ids = [x for x in image_ids if isinstance(x, str) and x.strip()]

    if not os.path.isdir(label_dir):
        return jsonify({"ok": True, "saved_image_ids": [], "saved_runs": [], "output_dir": output_dir})

    suffix = "_keypoints_coco133.json"
    saved_bases = set()
    saved_runs = set()
    for name in os.listdir(label_dir):
        if not name.endswith(suffix):
            continue
        base = name[:-len(suffix)]
        if not base:
            continue
        saved_bases.add(base)
        # Quy ước run là phần trước dấu "_" đầu tiên: D0001B_12 -> D0001B
        run_name = base.split("_", 1)[0]
        if run_name:
            saved_runs.add(run_name)

    saved_image_ids = []
    if image_ids:
        for image_id in image_ids:
            base = image_id_to_keypoints_base(image_id.strip())
            if base in saved_bases:
                saved_image_ids.append(image_id)

    return jsonify({
        "ok": True,
        "saved_image_ids": saved_image_ids,
        "saved_runs": sorted(saved_runs),
        "output_dir": output_dir
    })


@app.route("/api/keypoints/<image_id>", methods=["POST"])
def api_save_keypoints(image_id):
    body = request.get_json() or {}
    run = body.get("run") or request.args.get("run")
    if run:
        keypoints_dir, images_dir = get_run_dirs(run)
        output_dir = _resolve_output_dir(keypoints_dir, body)
    else:
        keypoints_dir, images_dir, output_dir = get_dirs()
        if body.get("output_folder"):
            output_dir = _resolve_output_dir(keypoints_dir, body)
    if "keypoints_2d" not in body:
        return jsonify({"error": "Missing keypoints_2d"}), 400
    kp_base = image_id_to_keypoints_base(image_id)
    json_name = f"{kp_base}_keypoints_coco133.json"
    src_path = os.path.join(keypoints_dir, json_name)
    if os.path.isfile(src_path):
        with open(src_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {"format": "coco_wholebody_133", "image_id": image_id}
    kp2d = body["keypoints_2d"]
    data["keypoints_2d"] = kp2d
    img_path = os.path.join(images_dir, image_id)
    if os.path.isfile(img_path):
        try:
            from PIL import Image
            with Image.open(img_path) as im:
                w, h = im.size
            data["keypoints_normalized"] = _normalize_from_2d(kp2d, w, h)
        except Exception:
            if "keypoints_normalized" in body:
                data["keypoints_normalized"] = body["keypoints_normalized"]
    elif "keypoints_normalized" in body:
        data["keypoints_normalized"] = body["keypoints_normalized"]
    label_dir = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL)
    image_out_dir = os.path.join(output_dir, OUTPUT_SUBDIR_IMAGE)
    os.makedirs(label_dir, exist_ok=True)
    os.makedirs(image_out_dir, exist_ok=True)
    out_json_path = os.path.join(label_dir, json_name)
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    if os.path.isfile(img_path):
        shutil.copy2(img_path, os.path.join(image_out_dir, image_id))
    return jsonify({"ok": True, "saved_to": out_json_path})


@app.route("/api/save_batch", methods=["POST"])
def api_save_batch():
    """Lưu keypoints cho nhiều ảnh đã chọn. Gửi run, output_folder, image_ids, và current_edited (ảnh đang sửa)."""
    body = request.get_json() or {}
    run = body.get("run")
    if not run:
        return jsonify({"error": "Thiếu run"}), 400
    keypoints_dir, images_dir = get_run_dirs(run)
    output_dir = _resolve_output_dir(keypoints_dir, body)
    image_ids = body.get("image_ids") or []
    current_edited = body.get("current_edited") or {}
    if not image_ids:
        return jsonify({"error": "Chọn ít nhất một ảnh để lưu"}), 400
    label_dir = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL)
    image_out_dir = os.path.join(output_dir, OUTPUT_SUBDIR_IMAGE)
    os.makedirs(label_dir, exist_ok=True)
    os.makedirs(image_out_dir, exist_ok=True)
    saved = []
    for image_id in image_ids:
        kp_base = image_id_to_keypoints_base(image_id)
        json_name = f"{kp_base}_keypoints_coco133.json"
        if image_id in current_edited:
            kp2d = current_edited[image_id].get("keypoints_2d")
            if not kp2d:
                continue
            data = {"format": "coco_wholebody_133",
                    "image_id": image_id, "keypoints_2d": kp2d}
            img_path = os.path.join(images_dir, image_id)
            if os.path.isfile(img_path):
                try:
                    from PIL import Image
                    with Image.open(img_path) as im:
                        w, h = im.size
                    data["keypoints_normalized"] = _normalize_from_2d(
                        kp2d, w, h)
                except Exception:
                    pass
        else:
            src_path = os.path.join(keypoints_dir, json_name)
            if not os.path.isfile(src_path):
                continue
            with open(src_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        out_json_path = os.path.join(label_dir, json_name)
        with open(out_json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        img_path = os.path.join(images_dir, image_id)
        if os.path.isfile(img_path):
            shutil.copy2(img_path, os.path.join(image_out_dir, image_id))
        saved.append(image_id)
    return jsonify({"ok": True, "saved": saved, "output_dir": output_dir})


@app.route("/api/save_batch_custom", methods=["POST"])
def api_save_batch_custom():
    """Lưu keypoints cho nhiều ảnh ở custom mode (folder ảnh hoặc video)."""
    body = request.get_json() or {}
    json_parent = body.get("json_parent", "").strip()
    image_parent = body.get("image_parent", "").strip()
    run = body.get("run", "").strip()
    image_ids = body.get("image_ids") or []
    current_edited = body.get("current_edited") or {}
    if not json_parent or not run:
        return jsonify({"error": "Thiếu json_parent hoặc run"}), 400
    if not image_ids:
        return jsonify({"error": "Chọn ít nhất một ảnh để lưu"}), 400
    keypoints_dir, images_dir, video_path, err = _resolve_custom_dirs(
        json_parent, image_parent, run)
    if err:
        return jsonify({"error": err}), 400
    if not os.path.isdir(keypoints_dir):
        return jsonify({"error": "Keypoints dir not found"}), 400
    if not video_path and (not images_dir or not os.path.isdir(images_dir)):
        return jsonify({"error": "Images dir not found"}), 400
    if video_path and not os.path.isfile(video_path):
        return jsonify({"error": "Video not found"}), 400

    out_name = (body.get("output_folder") or body.get("output_dir") or "").strip()
    if out_name:
        if os.path.isabs(out_name):
            output_dir = os.path.normpath(out_name)
        else:
            output_dir = os.path.abspath(os.path.join(APP_BASE, out_name))
    else:
        output_dir = DEFAULT_OUTPUT_ABSOLUTE

    label_dir = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL)
    image_out_dir = os.path.join(output_dir, OUTPUT_SUBDIR_IMAGE)
    os.makedirs(label_dir, exist_ok=True)
    os.makedirs(image_out_dir, exist_ok=True)

    saved = []
    for image_id in image_ids:
        kp_base = image_id_to_keypoints_base(image_id)
        json_name = f"{kp_base}_keypoints_coco133.json"
        src_json_path = os.path.join(keypoints_dir, json_name)

        if image_id in current_edited:
            kp2d = (current_edited.get(image_id) or {}).get("keypoints_2d")
            if not kp2d:
                continue
            data = {"format": "coco_wholebody_133",
                    "image_id": image_id, "keypoints_2d": kp2d}
        else:
            if not os.path.isfile(src_json_path):
                continue
            with open(src_json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            kp2d = data.get("keypoints_2d")

        img_path = os.path.join(images_dir, image_id) if images_dir else ""
        frame_bytes = None
        if video_path:
            frame_index = _resolve_video_frame_index(image_id, keypoints_dir)
            if frame_index is not None and frame_index >= 0:
                frame_bytes, _ = _read_video_frame_jpeg(video_path, frame_index)

        if image_id in current_edited and kp2d:
            if img_path and os.path.isfile(img_path):
                try:
                    from PIL import Image
                    with Image.open(img_path) as im:
                        w, h = im.size
                    data["keypoints_normalized"] = _normalize_from_2d(kp2d, w, h)
                except Exception:
                    pass
            elif frame_bytes is not None:
                try:
                    from io import BytesIO
                    from PIL import Image
                    with Image.open(BytesIO(frame_bytes)) as im:
                        w, h = im.size
                    data["keypoints_normalized"] = _normalize_from_2d(kp2d, w, h)
                except Exception:
                    pass

        out_json_path = os.path.join(label_dir, json_name)
        with open(out_json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        out_img_path = os.path.join(image_out_dir, image_id)
        if img_path and os.path.isfile(img_path):
            shutil.copy2(img_path, out_img_path)
        elif frame_bytes is not None:
            with open(out_img_path, "wb") as f:
                f.write(frame_bytes)

        saved.append(image_id)
    return jsonify({"ok": True, "saved": saved, "output_dir": output_dir})


@app.route("/api/images_custom", methods=["POST"])
def api_images_custom():
    """Liệt kê ảnh từ custom paths (ưu tiên json_parent + run)."""
    body = request.get_json() or {}
    json_parent = body.get("json_parent", "").strip()
    image_parent = body.get("image_parent", "").strip()
    run = body.get("run", "").strip()
    if json_parent:
        keypoints_dir, images_dir, video_path, err = _resolve_custom_dirs(
            json_parent, image_parent, run)
        if err:
            return jsonify({"error": err, "images": []}), 400
    else:
        keypoints_dir = ""
        video_path = ""
        images_dir = body.get("images_dir", "").strip()
    if video_path:
        if not os.path.isfile(video_path):
            return jsonify({"error": f"Video not found: {video_path}", "images": []}), 404
        files = _list_images_from_keypoints_dir(keypoints_dir)
        frame_offset = _infer_frame_offset_from_keypoints_dir(keypoints_dir)
        return jsonify({"images": files, "source": "video", "video_path": video_path, "frame_offset": frame_offset})
    if not images_dir or not os.path.isdir(images_dir):
        return jsonify({"error": f"Images dir not found: {images_dir}", "images": []}), 404
    try:
        files = [f for f in os.listdir(
            images_dir) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
        if os.path.isdir(os.path.join(json_parent, "label")):
            files = [f for f in files if f.startswith(run + "_")]
        files = sorted(files, key=lambda x: (len(x), x))
        return jsonify({"images": files})
    except Exception as e:
        return jsonify({"error": str(e), "images": []}), 500


def _discover_data_runs(data_dir):
    if os.path.isdir(os.path.join(data_dir, "label")) and os.path.isdir(os.path.join(data_dir, "image")):
        return sorted({run for name in os.listdir(os.path.join(data_dir, "label"))
                       if (run := _extract_run_from_label_filename(name))})
    if os.path.isdir(os.path.join(data_dir, "keypoints_coco133")):
        return [os.path.basename(os.path.normpath(data_dir))]
    return sorted(name for name in os.listdir(data_dir)
                  if os.path.isdir(os.path.join(data_dir, name, "keypoints_coco133")))


@app.route("/api/open_data_folder", methods=["POST"])
def api_open_data_folder():
    body = request.get_json() or {}
    data_dir = (body.get("data_dir") or "").strip()
    if body.get("browse"):
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            try:
                data_dir = filedialog.askdirectory(parent=root, title="Chọn thư mục chứa dữ liệu keypoint")
            finally:
                root.destroy()
        except Exception as exc:
            return jsonify({"error": f"Không mở được hộp chọn thư mục. Hãy nhập đường dẫn: {exc}"}), 400
        if not data_dir:
            return jsonify({"cancelled": True})
    if not data_dir or not os.path.isdir(data_dir):
        return jsonify({"error": "Thư mục dữ liệu không tồn tại"}), 400
    data_dir = os.path.abspath(data_dir)
    runs = _discover_data_runs(data_dir)
    if not runs:
        return jsonify({"error": "Không tìm thấy dữ liệu. Chọn thư mục chứa label/image hoặc các video có keypoints_coco133/images."}), 400
    output_dir = data_dir + "_labeled"
    try:
        for subdir in (OUTPUT_SUBDIR_LABEL, OUTPUT_SUBDIR_IMAGE):
            os.makedirs(os.path.join(output_dir, subdir), exist_ok=True)
    except OSError as exc:
        return jsonify({"error": f"Không tạo được thư mục lưu: {exc}"}), 400
    return jsonify({"data_dir": data_dir, "output_dir": output_dir, "runs": runs})


@app.route("/api/runs_custom", methods=["POST"])
def api_runs_custom():
    """Liệt kê id(run) từ json_parent theo format <json_parent>/<id>/keypoints_coco133."""
    body = request.get_json() or {}
    json_parent = body.get("json_parent", "").strip()
    if not json_parent or not os.path.isdir(json_parent):
        return jsonify({"error": f"json_parent not found: {json_parent}", "runs": []}), 404
    runs = _discover_data_runs(json_parent)
    return jsonify({"runs": runs, "json_parent": os.path.abspath(json_parent)})


@app.route("/api/image_custom/<path:filename>")
def api_image_custom(filename):
    """Phục vụ ảnh từ custom path."""
    json_parent = request.args.get("json_parent", "").strip()
    image_parent = request.args.get("image_parent", "").strip()
    run = request.args.get("run", "").strip()
    if json_parent:
        keypoints_dir, images_dir, video_path, err = _resolve_custom_dirs(
            json_parent, image_parent, run)
        if err:
            return jsonify({"error": err}), 400
    else:
        keypoints_dir = ""
        video_path = ""
        images_dir = request.args.get("images_dir", "").strip()
    if video_path:
        if not os.path.isfile(video_path):
            return jsonify({"error": f"Video not found: {video_path}"}), 404
        frame_index = _resolve_video_frame_index(filename, keypoints_dir)
        if frame_index is None:
            return jsonify({"error": f"Cannot parse frame index from image_id: {filename}"}), 400
        if frame_index < 0:
            return jsonify({"error": f"Frame index < 0 after offset: {frame_index}"}), 400
        frame_bytes, err = _read_video_frame_jpeg(video_path, frame_index)
        if err:
            return jsonify({"error": err}), 400
        return Response(frame_bytes, mimetype="image/jpeg")
    if not images_dir or not os.path.isdir(images_dir):
        return jsonify({"error": "Images dir not found"}), 400
    try:
        return send_from_directory(images_dir, filename)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/keypoints_custom/<image_id>", methods=["POST"])
def api_keypoints_custom(image_id):
    """Lấy keypoints từ custom path."""
    body = request.get_json() or {}
    json_parent = body.get("json_parent", "").strip()
    image_parent = body.get("image_parent", "").strip()
    run = body.get("run", "").strip()
    output_dir = _normalize_output_dir(
        body.get("output_dir", "").strip()
        or body.get("output_folder", "").strip()
        or DEFAULT_OUTPUT_ABSOLUTE
    )
    if json_parent:
        keypoints_dir, _, _, err = _resolve_custom_dirs(
            json_parent, image_parent, run)
        if err:
            return jsonify({"error": err}), 400
    else:
        keypoints_dir = body.get("keypoints_dir", "").strip()
    if not keypoints_dir or not os.path.isdir(keypoints_dir):
        return jsonify({"error": f"Keypoints dir not found: {keypoints_dir}"}), 404
    try:
        kp_base = image_id_to_keypoints_base(image_id)
        json_name = f"{kp_base}_keypoints_coco133.json"
        output_path = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL, json_name)
        path = output_path if os.path.isfile(output_path) else os.path.join(keypoints_dir, json_name)
        if not os.path.isfile(path):
            return jsonify({"error": f"Keypoints file not found: {json_name}"}), 404
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/keypoints_custom/<image_id>/save", methods=["POST"])
def api_save_keypoints_custom(image_id):
    """Lưu keypoints với custom paths."""
    body = request.get_json() or {}
    json_parent = body.get("json_parent", "").strip()
    image_parent = body.get("image_parent", "").strip()
    run = body.get("run", "").strip()
    if json_parent:
        keypoints_dir, images_dir, video_path, err = _resolve_custom_dirs(
            json_parent, image_parent, run)
        if err:
            return jsonify({"error": err}), 400
    else:
        video_path = ""
        keypoints_dir = body.get("keypoints_dir", "").strip()
        images_dir = body.get("images_dir", "").strip()
    output_dir = body.get("output_dir", "").strip() or DEFAULT_OUTPUT_ABSOLUTE

    if not keypoints_dir or not os.path.isdir(keypoints_dir):
        return jsonify({"error": f"Keypoints dir not found"}), 400
    if not video_path and (not images_dir or not os.path.isdir(images_dir)):
        return jsonify({"error": f"Images dir not found"}), 400
    if video_path and not os.path.isfile(video_path):
        return jsonify({"error": f"Video not found"}), 400

    if not os.path.isabs(output_dir):
        output_dir = os.path.abspath(os.path.join(APP_BASE, output_dir))

    try:
        if "keypoints_2d" not in body:
            return jsonify({"error": "Missing keypoints_2d"}), 400

        kp_base = image_id_to_keypoints_base(image_id)
        json_name = f"{kp_base}_keypoints_coco133.json"
        src_path = os.path.join(keypoints_dir, json_name)

        if os.path.isfile(src_path):
            with open(src_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {"format": "coco_wholebody_133", "image_id": image_id}

        kp2d = body["keypoints_2d"]
        data["keypoints_2d"] = kp2d

        img_path = os.path.join(images_dir, image_id) if images_dir else ""
        frame_bytes = None
        if video_path:
            frame_index = _resolve_video_frame_index(image_id, keypoints_dir)
            if frame_index is not None:
                frame_bytes, _ = _read_video_frame_jpeg(video_path, frame_index)
        if img_path and os.path.isfile(img_path):
            try:
                from PIL import Image
                with Image.open(img_path) as im:
                    w, h = im.size
                data["keypoints_normalized"] = _normalize_from_2d(kp2d, w, h)
            except Exception:
                if "keypoints_normalized" in body:
                    data["keypoints_normalized"] = body["keypoints_normalized"]
        elif frame_bytes is not None:
            try:
                from PIL import Image
                from io import BytesIO
                with Image.open(BytesIO(frame_bytes)) as im:
                    w, h = im.size
                data["keypoints_normalized"] = _normalize_from_2d(kp2d, w, h)
            except Exception:
                if "keypoints_normalized" in body:
                    data["keypoints_normalized"] = body["keypoints_normalized"]
        elif "keypoints_normalized" in body:
            data["keypoints_normalized"] = body["keypoints_normalized"]

        label_dir = os.path.join(output_dir, OUTPUT_SUBDIR_LABEL)
        image_out_dir = os.path.join(output_dir, OUTPUT_SUBDIR_IMAGE)
        os.makedirs(label_dir, exist_ok=True)
        os.makedirs(image_out_dir, exist_ok=True)

        out_json_path = os.path.join(label_dir, json_name)
        with open(out_json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        out_img_path = os.path.join(image_out_dir, image_id)
        if img_path and os.path.isfile(img_path):
            shutil.copy2(img_path, os.path.join(image_out_dir, image_id))
        elif frame_bytes is not None:
            with open(out_img_path, "wb") as f:
                f.write(frame_bytes)

        return jsonify({"ok": True, "saved_to": out_json_path})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/export_run_summary_excel")
def api_export_run_summary_excel():
    output_dir = _normalize_output_dir(
        request.args.get("output_dir", "").strip() or os.path.join(APP_BASE, "output")
    )
    json_parent = request.args.get("json_parent", "").strip()
    image_parent = request.args.get("image_parent", "").strip()
    try:
        from openpyxl import Workbook
        from openpyxl.chart import BarChart, Reference
    except Exception:
        return jsonify({"error": "Thiếu thư viện openpyxl, vui lòng cài: pip install openpyxl"}), 500

    if json_parent:
        totals = _count_total_images_by_run_custom_image_parent(json_parent, image_parent)
    else:
        totals = _count_total_images_by_run_default_image_dir()
    processed = _count_processed_images_by_run(output_dir)
    all_runs = sorted(set(totals.keys()) | set(processed.keys()))
    if not all_runs:
        return jsonify({"error": "Không có dữ liệu run để xuất thống kê"}), 400

    wb = Workbook()
    ws = wb.active
    ws.title = "ThongKeRun"
    ws.append(["Run ID", "Anh da xu ly", "Tong so anh", "Phan tram"])

    for run in all_runs:
        done = int(processed.get(run, 0))
        total = int(totals.get(run, 0))
        ratio = (done / total) if total > 0 else 0
        ws.append([run, done, total, ratio])

    total_runs = len(all_runs)
    total_done = sum(processed.get(run, 0) for run in all_runs)
    total_images = sum(totals.get(run, 0) for run in all_runs)
    total_ratio = (total_done / total_images) if total_images > 0 else 0
    ws.append(["TONG", total_done, total_images, total_ratio])

    for row in range(2, ws.max_row + 1):
        ws.cell(row=row, column=4).number_format = "0.00%"

    ws["F1"] = "Tong run id"
    ws["G1"] = total_runs

    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 12
    ws.column_dimensions["F"].width = 14
    ws.column_dimensions["G"].width = 12

    # Chart là optional: nếu không tạo được thì vẫn xuất file.
    try:
        if total_runs > 0:
            chart = BarChart()
            chart.title = "Ty le xu ly theo run"
            chart.y_axis.title = "Phan tram"
            chart.x_axis.title = "Run ID"
            data_ref = Reference(ws, min_col=4, min_row=1, max_row=1 + total_runs)
            cats_ref = Reference(ws, min_col=1, min_row=2, max_row=1 + total_runs)
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(cats_ref)
            chart.height = 7
            chart.width = 15
            ws.add_chart(chart, "F3")
    except Exception:
        pass

    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(
        out,
        as_attachment=True,
        download_name="run_summary.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


if __name__ == "__main__":
    port = 5050
    print("\n  → Mở trình duyệt:")
    print("     Trên cùng máy:  http://127.0.0.1:{}/".format(port))
    print("     Từ máy khác:    http://<IP-máy-này>:{}/  (mở firewall port {} nếu cần)\n".format(port, port))
    app.run(host="0.0.0.0", port=port, debug=True)
