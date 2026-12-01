# Train a YOLO person detector for the SAR drones

This package contains a labelled dataset of a missing person photographed from a drone's
down-facing RGB camera, made in our search-and-rescue simulation (PX4 + Gazebo Harmonic), and
the steps to train a YOLO model on it with Ultralytics.

## What is in the package

| File / folder | Contents |
|---|---|
| `yolo_dataset/images/train`, `images/val` | 1280 × 960 JPEG images from the drone's down camera |
| `yolo_dataset/labels/train`, `labels/val` | one `.txt` per image, YOLO format |
| `yolo_dataset/data.yaml` | dataset description for Ultralytics (1 class: `person`); it has no `path:` line, so it works wherever the folder is unzipped |
| `yolo_dataset/preview.jpg` | sample images with their boxes drawn, to check the labels |
| `make_yolo_dataset.py` | the generator, to make more images (needs our simulation) |
| `YOLO_TRAINING.md` | this guide |

**Label format:** one line per person, `0 x_center y_center width height`, all values
normalised to 0..1 of the image size. Class `0` = person. An **empty** label file means the image
contains no person (about 15 % of the images, so the model also learns what is *not* a person).

**How the images were made:** a camera identical to the drone's (1280 × 960, 1.74 rad / 100°
horizontal field of view) was placed at random heights 6–40 m above the person, with random
offsets, headings and up to ±14° tilt. The person was moved to random spots on a 500 × 500 m
mountain, standing or lying, with random heading. The boxes are **computed**, not drawn by hand:
every vertex of the person's 3D model is projected into the image, so they are exact. Views where
a ridge hides the person were skipped.

**Note:** the person is often **small** (from about 6 px wide at 40 m to a few hundred px close
up). Train at a large image size (`imgsz=1280`, see below), or small people disappear when the
image is shrunk.

## Option A: Google Colab (free GPU, easiest)

1. Upload `SAR_yolo_person_dataset.zip` to your Google Drive.
2. Open https://colab.research.google.com, **New notebook**, then
   **Runtime → Change runtime type → T4 GPU**.
3. Run these cells:

```python
from google.colab import drive
drive.mount('/content/drive')
!unzip -q /content/drive/MyDrive/SAR_yolo_person_dataset.zip -d /content
!pip install -q ultralytics
```

```python
!yolo detect train data=/content/yolo_dataset/data.yaml model=yolov8n.pt imgsz=1280 epochs=100 batch=8 patience=20
```

4. The trained model is `runs/detect/train/weights/best.pt`. Copy it to Drive:
   `!cp runs/detect/train/weights/best.pt /content/drive/MyDrive/sar_person_best.pt`

## Option B: your own PC (Linux or Windows)

You need Python 3.8+. An NVIDIA GPU is strongly recommended; on a CPU, training takes hours.

```bash
# 1. Unzip
unzip SAR_yolo_person_dataset.zip
cd yolo_dataset

# 2. Install (with an NVIDIA GPU, first install PyTorch with CUDA from https://pytorch.org)
pip install ultralytics

# 3. Train
yolo detect train data=data.yaml model=yolov8n.pt imgsz=1280 epochs=100 batch=8 patience=20
```

If the GPU runs out of memory, lower `batch` (4 or 2). Use `model=yolov8s.pt` for a bigger, more
accurate (slower) model.

## Check the result

```bash
# accuracy on the validation images (precision, recall, mAP50, mAP50-95)
yolo detect val model=runs/detect/train/weights/best.pt data=data.yaml imgsz=1280

# draw the model's detections on the validation images (saved under runs/detect/predict)
yolo detect predict model=runs/detect/train/weights/best.pt source=images/val imgsz=1280 conf=0.25
```

Look at `runs/detect/train/results.png` (training curves) and `confusion_matrix.png`. A good model
on this dataset should reach mAP50 above 0.9. If small, far-away people are missed, train longer or
with `model=yolov8s.pt`.

## Export for the drone software

```bash
yolo export model=runs/detect/train/weights/best.pt format=onnx imgsz=1280   # optional, for ONNX runtimes
```

Send back `best.pt` (and `best.onnx` if exported). In the simulation the model will run on the
ROS 2 topic `/droneN/down_camera/image_raw` (sensor_msgs/Image, rgb8, 1280 × 960) to confirm
the thermal detections.

## Making more or different images

`make_yolo_dataset.py` needs the SAR simulation (PX4-Autopilot with Gazebo Harmonic and the
`sar_sim` project installed, see the project README):

```bash
python3 ~/sar_sim/tools/make_yolo_dataset.py --images 2000 --out ~/sar_sim/yolo_dataset_big --seed 2
```

Options: `--negatives 0.15` (share of images without a person), `--val 0.15` (validation share),
`--seed` (different random scenes).

## Limits of this dataset

- One person model (Rescue Randy, yellow high-visibility suit) on one terrain type, in daylight.
  A model trained only on this will work in the simulation, but needs real or more varied images
  (other clothes, grass, rocks, shadows, night) before it is used on a real drone.
- Simulated camera: no motion blur, lens distortion or compression artefacts.
