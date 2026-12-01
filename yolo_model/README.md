
# SAR Drone - YOLO V1

## Model
YOLOv8n

## Dataset
Source: Gazebo Simulator
Total images: 800
Training images: 678
Validation images: 122
Classes: person

## Training
Epochs: 50
Image size: 640
Batch size: 16
Optimizer: AdamW
GPU: Tesla T4

## Validation Results
Precision: 99.9%
Recall: 100%
mAP50: 100%
mAP50-95: 79.9%

## Installation
pip install -r requirements.txt

## Usage
python inference.py --source test.jpg

## Limitations
The model was trained on synthetic Gazebo data.
Performance on real-world images is poor.
Independent simulation testing is still required.
ROS 2 integration is not yet completed.
