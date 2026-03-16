#!/usr/bin/env python3
"""
Tool chỉnh sửa keypoints COCO 133: load keypoints từ folder, hiển thị lên ảnh, sửa và Save vào folder mới.
Chạy: python edit_keypoints_app.py
Mở: http://127.0.0.1:5050
"""
import json
import os
import shutil
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

# Thư mục gốc (path tuyệt đối)
APP_BASE = os.path.abspath(Path(__file__).parent)
# Thư mục chứa mọi run (D0001B, D0002, ...)
OUTPUTS_JSON_BASE = os.path.join(APP_BASE, "data", "outputs_json")
# Thư mục ảnh dùng chung cho mọi run
IMAGES_DIR = os.path.join(APP_BASE, "data", "images")
# Folder lưu mặc định (path tuyệt đối). Bên trong có 2 folder: image, label
DEFAULT_OUTPUT_ABSOLUTE = os.path.join(APP_BASE, "edited_keypoints")
# Ảnh tham chiếu đối chiếu keypoints (bên cạnh canvas)
REFERENCE_IMAGE_NAME = "bf0dc5736feee1b0b8ff.jpg"
OUTPUT_SUBDIR_IMAGE = "image"
OUTPUT_SUBDIR_LABEL = "label"

app = Flask(__name__, static_folder=None)


def get_run_dirs(run):
    """Trả về (keypoints_dir, images_dir) cho run đã chọn. Ảnh lấy từ data/images chung."""
    base = os.path.join(OUTPUTS_JSON_BASE, run)
    return (
        os.path.join(base, "keypoints_coco133"),
        IMAGES_DIR,
    )


def image_id_to_keypoints_base(image_id: str) -> str:
    """Ảnh và keypoints đồng bộ cùng index: D0001B_0.jpg <-> D0001B_0_keypoints_coco133.json."""
    return image_id.rsplit(".", 1)[0] if "." in image_id else image_id


def get_dirs():
    run = request.args.get("run")
    if run:
        kp_dir, img_dir = get_run_dirs(run)
        return kp_dir, img_dir, DEFAULT_OUTPUT_ABSOLUTE
    kp = request.args.get("keypoints_dir")
    img = request.args.get("images_dir")
    out = request.args.get("output_dir")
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
    path = os.path.join(APP_BASE, REFERENCE_IMAGE_NAME)
    if not os.path.isfile(path):
        return jsonify({"error": "Reference image not found"}), 404
    return send_from_directory(APP_BASE, REFERENCE_IMAGE_NAME)


@app.route("/api/runs")
def api_runs():
    """Liệt kê tất cả run trong outputs_json (có cả keypoints_coco133 và images)."""
    if not os.path.isdir(OUTPUTS_JSON_BASE):
        return jsonify({"runs": [], "base": OUTPUTS_JSON_BASE})
    runs = []
    for name in sorted(os.listdir(OUTPUTS_JSON_BASE)):
        path = os.path.join(OUTPUTS_JSON_BASE, name)
        if not os.path.isdir(path):
            continue
        kp_dir = os.path.join(path, "keypoints_coco133")
        if os.path.isdir(kp_dir):
            runs.append(name)
    return jsonify({"runs": runs, "base": OUTPUTS_JSON_BASE})


@app.route("/api/config")
def api_config():
    run = request.args.get("run")
    if run:
        kp_dir, img_dir = get_run_dirs(run)
        return jsonify({
            "run": run,
            "keypoints_dir": os.path.abspath(kp_dir),
            "images_dir": os.path.abspath(img_dir),
            "output_dir": DEFAULT_OUTPUT_ABSOLUTE,
            "default_output_absolute": DEFAULT_OUTPUT_ABSOLUTE,
        })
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
    files = [f for f in os.listdir(images_dir) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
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
    keypoints_dir, _, _ = get_dirs()
    # Ảnh D0001B_0.jpg -> keypoints D0001B_1_keypoints_coco133.json (ảnh index 0, keypoints từ 1)
    kp_base = image_id_to_keypoints_base(image_id)
    json_name = f"{kp_base}_keypoints_coco133.json"
    path = os.path.join(keypoints_dir, json_name)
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
    out_name = (body or {}).get("output_folder", "").strip() or DEFAULT_OUTPUT_ABSOLUTE
    if os.path.isabs(out_name):
        return os.path.normpath(out_name)
    return os.path.abspath(os.path.join(APP_BASE, out_name))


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
            data = {"format": "coco_wholebody_133", "image_id": image_id, "keypoints_2d": kp2d}
            img_path = os.path.join(images_dir, image_id)
            if os.path.isfile(img_path):
                try:
                    from PIL import Image
                    with Image.open(img_path) as im:
                        w, h = im.size
                    data["keypoints_normalized"] = _normalize_from_2d(kp2d, w, h)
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


if __name__ == "__main__":
    port = 5050
    print("\n  → Mở trình duyệt:")
    print("     Trên cùng máy:  http://127.0.0.1:{}/".format(port))
    print("     Từ máy khác:    http://<IP-máy-này>:{}/  (mở firewall port {} nếu cần)\n".format(port, port))
    app.run(host="0.0.0.0", port=port, debug=True)
