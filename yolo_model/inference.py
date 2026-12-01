
from ultralytics import YOLO
from pathlib import Path
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--source", required=True)
args = parser.parse_args()

root = Path(__file__).resolve().parent

model = YOLO(str(root / "weights/best.pt"))

model.predict(
    source=args.source,
    conf=0.25,
    imgsz=640,
    save=True
)
