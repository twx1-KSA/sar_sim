"""RGB person detector for the confirmation drone's photos: the team's YOLOv8n model
(yolo_model/weights/best.pt, trained on 800 simulator images, one class: person), exported to
ONNX by yolo_model/export_onnx.sh.

Runs with onnxruntime only: no PyTorch/Ultralytics in the ROS Python, so ROS's NumPy 1.x and
OpenCV stay untouched.

    det = PersonDetector.load()             # None if onnxruntime or the model is missing
    boxes = det.detect(rgb)                 # [(x1, y1, x2, y2, score)] in image pixels

Handles both ONNX output layouts:
- end-to-end (YOLO26 default, NMS-free): (1, N, 6) = x1, y1, x2, y2, score, class
- classic: (1, 4 + classes, anchors) = cx, cy, w, h, class scores...  (NMS done here)
"""

import os

import numpy as np

from sar_geo import REPO_DIR

MODELS_DIR = os.path.join(REPO_DIR, "yolo_model", "weights")
DEFAULT_MODELS = ["best.onnx"]
PERSON_CLASS = 0          # the model's only class


def letterbox(img, size):
    """Resize keeping aspect ratio and pad to size x size with grey (as Ultralytics does).
    Returns (padded HxWx3 uint8, scale, (pad_x, pad_y))."""
    h, w = img.shape[:2]
    scale = min(size / h, size / w)
    nh, nw = int(round(h * scale)), int(round(w * scale))
    try:                                    # bilinear, like Ultralytics' own preprocessing
        from PIL import Image
        resized = np.asarray(Image.fromarray(img).resize((nw, nh), Image.BILINEAR))
    except ImportError:                     # nearest neighbour without PIL
        rows = np.minimum((np.arange(nh) / scale).astype(int), h - 1)
        cols = np.minimum((np.arange(nw) / scale).astype(int), w - 1)
        resized = img[rows][:, cols]
    out = np.full((size, size, 3), 114, np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    out[py:py + nh, px:px + nw] = resized
    return out, scale, (px, py)


def nms(boxes, scores, iou_thr):
    order = np.argsort(-scores)
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(boxes[i, 0], boxes[order[1:], 0])
        yy1 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
        xx2 = np.minimum(boxes[i, 2], boxes[order[1:], 2])
        yy2 = np.minimum(boxes[i, 3], boxes[order[1:], 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area = lambda b: (b[..., 2] - b[..., 0]) * (b[..., 3] - b[..., 1])  # noqa: E731
        iou = inter / (area(boxes[i]) + area(boxes[order[1:]]) - inter + 1e-9)
        order = order[1:][iou < iou_thr]
    return keep


def decode(output, conf, scale, pad, img_wh, iou_thr=0.5):
    """Raw ONNX output -> [(x1, y1, x2, y2, score)] persons in original image pixels."""
    out = np.asarray(output)[0]
    if out.ndim == 2 and out.shape[-1] == 6:                     # end-to-end
        sel = (out[:, 4] >= conf) & (out[:, 5].round() == PERSON_CLASS)
        boxes, scores = out[sel, :4].astype(np.float64), out[sel, 4].astype(np.float64)
    else:                                                        # classic: (4 + nc, anchors)
        if out.shape[0] > out.shape[1]:
            out = out.T
        cls_scores = out[4:]
        best = cls_scores.argmax(axis=0)
        score = cls_scores.max(axis=0)
        sel = (score >= conf) & (best == PERSON_CLASS)
        cx, cy, w, h = out[:4, sel]
        boxes = np.column_stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]).astype(np.float64)
        scores = score[sel].astype(np.float64)
        if len(scores):
            keep = nms(boxes, scores, iou_thr)
            boxes, scores = boxes[keep], scores[keep]
    if not len(scores):
        return []
    boxes[:, [0, 2]] = (boxes[:, [0, 2]] - pad[0]) / scale
    boxes[:, [1, 3]] = (boxes[:, [1, 3]] - pad[1]) / scale
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, img_wh[0])
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, img_wh[1])
    return [tuple(b) + (float(s),) for b, s in sorted(zip(boxes.tolist(), scores), key=lambda x: -x[1])]


class PersonDetector:
    def __init__(self, model_path, conf=0.35, threads=2):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads       # leave the CPU to Gazebo
        self.session = ort.InferenceSession(model_path, opts, providers=["CPUExecutionProvider"])
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.size = inp.shape[2] if isinstance(inp.shape[2], int) else 640
        self.conf = conf
        self.model_path = model_path

    @classmethod
    def load(cls, model_path=None, conf=0.35, log=print):
        """The detector, or None (with a log line saying why) if it can't run."""
        candidates = [model_path] if model_path else [os.path.join(MODELS_DIR, m) for m in DEFAULT_MODELS]
        path = next((p for p in candidates if p and os.path.isfile(p)), None)
        if path is None:
            log(f"RGB person check off: no model ({', '.join(candidates)}); run yolo_model/export_onnx.sh")
            return None
        try:
            det = cls(path, conf)
        except ImportError:
            log("RGB person check off: onnxruntime missing (pip3 install --user onnxruntime)")
            return None
        log(f"RGB person check on: {os.path.basename(path)}, confidence >= {conf}")
        return det

    def detect(self, rgb):
        """rgb: HxWx3 uint8. Returns [(x1, y1, x2, y2, score)] persons, best first."""
        img, scale, pad = letterbox(rgb, self.size)
        x = np.ascontiguousarray(img.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        out = self.session.run(None, {self.input_name: x})[0]
        return decode(out, self.conf, scale, pad, (rgb.shape[1], rgb.shape[0]))


def annotate(rgb, boxes, color=(40, 220, 90)):
    """Copy of the image (PIL) with each person box and its confidence drawn on it."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.fromarray(rgb)
    d = ImageDraw.Draw(img)
    lw = max(2, img.width // 400)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(14, img.width // 50))
    except OSError:
        font = ImageFont.load_default()
    for x1, y1, x2, y2, score in boxes:
        d.rectangle([x1, y1, x2, y2], outline=color, width=lw)
        label = f"person {score:.2f}"
        tb = d.textbbox((0, 0), label, font=font)
        ty = y1 - (tb[3] - tb[1]) - 6 if y1 > 30 else y2 + 2
        d.rectangle([x1, ty, x1 + tb[2] - tb[0] + 8, ty + tb[3] - tb[1] + 6], fill=color)
        d.text((x1 + 4, ty + 1 - tb[1]), label, fill=(0, 0, 0), font=font)
    return img
