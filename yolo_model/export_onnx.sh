#!/usr/bin/env bash
# Convert the team's YOLOv8n person model (weights/best.pt) to ONNX for the coordinator.
# Run once (about 1 GB of downloads the first time):  ~/sar_sim/yolo_model/export_onnx.sh
#
# Uses a separate Python environment (~/sar_sim/.venv-yolo) for PyTorch + Ultralytics: they pull
# in NumPy 2 and pip OpenCV, which would break ROS 2 Humble's Python. The coordinator itself only
# needs onnxruntime (pip3 install --user onnxruntime "numpy<2").
set -e
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$(dirname "$HERE")/.venv-yolo"
if [ ! -x "$VENV/bin/python" ]; then
    pip3 install --user -q virtualenv
    python3 -m virtualenv -q "$VENV"
    "$VENV/bin/pip" install -q --upgrade pip
    "$VENV/bin/pip" install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
    "$VENV/bin/pip" install -q ultralytics onnx onnxslim onnxruntime
fi
cd "$HERE/weights"
"$VENV/bin/python" -c "
from ultralytics import YOLO
print('exported', YOLO('best.pt').export(format='onnx', imgsz=640, simplify=True))"
python3 -c "import onnxruntime" 2>/dev/null || pip3 install --user -q onnxruntime "numpy<2"
