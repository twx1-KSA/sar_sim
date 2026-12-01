
from ultralytics import YOLO

model = YOLO("yolov8n.pt")

model.train(
    data="yolo_dataset/data.yaml",
    epochs=50,
    imgsz=640,
    batch=16,
    patience=15,
    device=0,
    plots=True
)
