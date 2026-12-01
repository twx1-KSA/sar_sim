#!/usr/bin/env python3
"""Generate a labelled YOLO dataset of the missing person seen from a drone's down camera.

    python3 ~/sar_sim/tools/make_yolo_dataset.py --images 600 --out ~/sar_sim/yolo_dataset

How it works (no PX4 needed, Gazebo only):
  - Starts Gazebo headless with the SAR world (or uses one already running: --no-start).
  - Spawns a camera identical to the drone's down RGB camera (1280x960, 1.74 rad FOV).
  - For every sample: moves the person to a random spot on the mountain (standing or lying, random
    heading), then the camera to a random height (6-40 m above the person), offset and small tilt.
  - Labels are computed, not drawn by hand: every vertex of the person's 3D mesh is projected into
    the image with the camera pose and intrinsics, and the YOLO box is their bounding rectangle.
  - About 15 % of the images show no person (empty label file), to teach the model what is NOT a
    person. Views where a ridge hides the person are skipped.

Output (YOLO / Ultralytics format):
  OUT/images/{train,val}/*.jpg   OUT/labels/{train,val}/*.txt   OUT/data.yaml   OUT/preview.jpg
  Label line: "0 x_center y_center width height" (normalised 0..1), class 0 = person.
"""
import argparse
import math
import os
import random
import re
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

SAR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SAR, "ros2"))
from sar_geo import Terrain  # noqa: E402

WORLD = "sar_mountain"
PERSON = "missing_person_1"
CAM = "dataset_cam"
W, H, HFOV = 1280, 960, 1.74          # same as the drone's down camera (mono_cam_down)
FX = (W / 2) / math.tan(HFOV / 2)
CX, CY = W / 2, H / 2

CAM_SDF = f"""<?xml version="1.0"?>
<sdf version="1.9"><model name="{CAM}"><static>false</static>
  <link name="link"><gravity>false</gravity>
    <inertial><mass>0.1</mass><inertia><ixx>1e-4</ixx><iyy>1e-4</iyy><izz>1e-4</izz></inertia></inertial>
    <sensor name="cam" type="camera">
      <camera><horizontal_fov>{HFOV}</horizontal_fov>
        <image><width>{W}</width><height>{H}</height></image>
        <clip><near>0.1</near><far>3000</far></clip></camera>
      <always_on>1</always_on><update_rate>10</update_rate><topic>{CAM}/image</topic>
    </sensor></link></model></sdf>"""


def rot(roll, pitch, yaw):
    """World-from-body rotation for Gazebo's roll-pitch-yaw (extrinsic X, Y, Z)."""
    cr, sr, cp, sp, cy, sy = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return rz @ ry @ rx


def quat(roll, pitch, yaw):
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy)   # w, x, y, z


def person_vertices():
    s = open(os.path.join(SAR, "gz/models/sar_person/meshes/rescue_randy.dae")).read()
    data = re.search(r'<float_array id="[^"]*POSITION[^"]*"[^>]*>([^<]*)</float_array>', s, re.I).group(1)
    return np.array(data.split(), float).reshape(-1, 3) * 0.01      # centimetres -> metres, Z up, feet at 0


def project(points, cam_pos, cam_rpy):
    """Pixel coordinates of world points in the camera (X forward, Y left, Z up). None if behind."""
    p = (points - cam_pos) @ rot(*cam_rpy)        # = R^T (P - C) for each row
    if np.any(p[:, 0] <= 0.1):
        return None
    return np.stack([CX - FX * p[:, 1] / p[:, 0], CY - FX * p[:, 2] / p[:, 0]], axis=1)


class Gz:
    def __init__(self):
        from gz.msgs10.boolean_pb2 import Boolean
        from gz.msgs10.entity_factory_pb2 import EntityFactory
        from gz.msgs10.image_pb2 import Image as GzImage
        from gz.msgs10.pose_pb2 import Pose
        from gz.transport13 import Node
        self.Boolean, self.EntityFactory, self.Pose = Boolean, EntityFactory, Pose
        self.node = Node()
        self.last = None              # (sim time, rgb array)
        self.node.subscribe(GzImage, f"/{CAM}/image", self.on_image)

    def on_image(self, msg):
        t = msg.header.stamp.sec + msg.header.stamp.nsec * 1e-9
        img = np.frombuffer(msg.data, np.uint8)
        if len(img) == msg.width * msg.height * 3:
            self.last = (t, img.reshape(msg.height, msg.width, 3))

    def call(self, service, req, rep_type, timeout=5000):
        ok, rep = self.node.request(service, req, type(req), rep_type, timeout)
        return ok and getattr(rep, "data", True)

    def spawn_camera(self):
        req = self.EntityFactory()
        req.sdf = CAM_SDF
        req.pose.position.z = 100
        return self.call(f"/world/{WORLD}/create", req, self.Boolean)

    def set_pose(self, name, xyz, rpy):
        req = self.Pose()
        req.name = name
        req.position.x, req.position.y, req.position.z = map(float, xyz)
        q = quat(*rpy)
        req.orientation.w, req.orientation.x, req.orientation.y, req.orientation.z = q
        return self.call(f"/world/{WORLD}/set_pose", req, self.Boolean)

    def fresh_image(self, after, timeout=30):
        """First image taken at least 0.25 s of sim time after `after` (so it shows the new poses)."""
        end = time.time() + timeout
        while time.time() < end:
            if self.last and self.last[0] >= after + 0.25:
                return self.last[1].copy()
            time.sleep(0.02)
        return None


def start_gazebo():
    env_sh = os.path.expanduser("~/PX4-Autopilot/build/px4_sitl_default/gz_env.sh")
    world = os.path.expanduser(f"~/PX4-Autopilot/Tools/simulation/gz/worlds/{WORLD}.sdf")
    soft = "export LIBGL_ALWAYS_SOFTWARE=1; " if subprocess.run(
        ["systemd-detect-virt", "-q"]).returncode == 0 else ""
    cmd = f"source '{env_sh}'; {soft}exec gz sim --verbose=1 -r -s '{world}'"
    return subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)


def line_of_sight(terrain, a, b, step=1.0):
    """True if the straight line a->b (world xyz, z relative to the world origin) clears the terrain."""
    n = max(2, int(np.linalg.norm(b - a) / step))
    for f in np.linspace(0.05, 0.9, n):
        p = a + (b - a) * f
        if p[2] < terrain.height_amsl(p[0], p[1]) - terrain.origin_alt + 0.3:
            return False
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--images", type=int, default=600, help="number of images to generate")
    ap.add_argument("--out", default=os.path.join(SAR, "yolo_dataset"))
    ap.add_argument("--val", type=float, default=0.15, help="fraction for the validation split")
    ap.add_argument("--negatives", type=float, default=0.15, help="fraction of images without a person")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-start", action="store_true", help="use a Gazebo that is already running")
    args = ap.parse_args()
    random.seed(args.seed)
    np.random.seed(args.seed)

    for split in ("train", "val"):
        os.makedirs(f"{args.out}/images/{split}", exist_ok=True)
        os.makedirs(f"{args.out}/labels/{split}", exist_ok=True)
    terrain = Terrain()
    if not hasattr(terrain, "origin_alt"):
        terrain.origin_alt = 600.0
    verts = person_vertices()

    gz_proc = None if args.no_start else start_gazebo()
    try:
        gz = Gz()
        for _ in range(60):                      # wait for the world to come up
            if gz.spawn_camera():
                break
            time.sleep(2)
        else:
            sys.exit("could not reach Gazebo (world sar_mountain)")
        print("camera spawned; waiting for images ...", flush=True)
        if gz.fresh_image(-1, timeout=120) is None:
            sys.exit("no images from the dataset camera")

        made, tries, previews = 0, 0, []
        while made < args.images and tries < args.images * 4:
            tries += 1
            # Person: random spot on the mountain (not at the launch site), standing or lying.
            r, a = random.uniform(15, 200), random.uniform(0, 2 * math.pi)
            pe, pn = r * math.cos(a), r * math.sin(a)
            ground = terrain.height_amsl(pe, pn) - terrain.origin_alt
            lying = random.random() < 0.4
            p_rpy = (random.choice([1.5708, -1.5708]) if lying else 0.0, 0.0, random.uniform(-math.pi, math.pi))
            body = verts @ rot(*p_rpy).T                          # mesh in world orientation, at 0,0,0
            if lying:
                # On a slope a lying body would sink into the hill: rest it on the highest ground
                # under its outline (sampled every ~30 cm along the body).
                pts = body[:: max(1, len(body) // 60), :2] + (pe, pn)
                under = max(terrain.height_amsl(x, y) for x, y in pts) - terrain.origin_alt
                p_pos = np.array([pe, pn, under - body[:, 2].min() + 0.03])
            else:
                p_pos = np.array([pe, pn, ground])
            world_verts = body + p_pos

            # Camera: 6-40 m above the person (most at search heights), offset, small tilt.
            agl = random.choice([random.uniform(6, 15), random.uniform(12, 25), random.uniform(20, 40)])
            half = agl * math.tan(HFOV / 2)                       # half the ground footprint width
            negative = random.random() < args.negatives
            spread = random.uniform(1.3, 3.0) if negative else random.uniform(0, 0.75)
            ang = random.uniform(0, 2 * math.pi)
            off = spread * half * random.random() ** (0.0 if negative else 0.5)
            c_pos = np.array([pe + off * math.cos(ang), pn + off * math.sin(ang), p_pos[2] + agl])
            c_rpy = (random.uniform(-0.25, 0.25), math.pi / 2 + random.uniform(-0.25, 0.25),
                     random.uniform(-math.pi, math.pi))
            if c_pos[2] < terrain.height_amsl(c_pos[0], c_pos[1]) - terrain.origin_alt + 3:
                continue                                          # camera inside a hill

            uv = project(world_verts, c_pos, c_rpy)
            label = ""
            if uv is not None and not negative:
                x0, y0 = uv.min(0)
                x1, y1 = uv.max(0)
                area = (x1 - x0) * (y1 - y0)
                cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
                vis = max(0, cx1 - cx0) * max(0, cy1 - cy0)
                if area <= 0 or vis < 0.6 * area or (cx1 - cx0) < 6 or (cy1 - cy0) < 6:
                    continue                                      # mostly outside the image or too tiny
                if not line_of_sight(terrain, c_pos, p_pos + np.array([0, 0, 0.5])):
                    continue                                      # hidden behind the terrain
                label = (f"0 {(cx0 + cx1) / 2 / W:.6f} {(cy0 + cy1) / 2 / H:.6f} "
                         f"{(cx1 - cx0) / W:.6f} {(cy1 - cy0) / H:.6f}\n")
            elif uv is not None and negative:
                x0, y0 = uv.min(0)
                x1, y1 = uv.max(0)
                if x1 > -50 and x0 < W + 50 and y1 > -50 and y0 < H + 50:
                    continue                                      # "negative" that still shows the person

            t_before = gz.last[0] if gz.last else 0
            if not (gz.set_pose(PERSON, p_pos, p_rpy) and gz.set_pose(CAM, c_pos, c_rpy)):
                print("set_pose failed; is the world running?", flush=True)
                continue
            img = gz.fresh_image(t_before)
            if img is None:
                print("timed out waiting for an image", flush=True)
                continue
            split = "val" if random.random() < args.val else "train"
            name = f"sar_{made:05d}"
            Image.fromarray(img).save(f"{args.out}/images/{split}/{name}.jpg", quality=92)
            with open(f"{args.out}/labels/{split}/{name}.txt", "w") as f:
                f.write(label)
            if label and len(previews) < 12:
                previews.append((img, label))
            made += 1
            if made % 25 == 0:
                print(f"{made}/{args.images} images", flush=True)

        with open(f"{args.out}/data.yaml", "w") as f:
            f.write(f"# YOLO dataset: missing person seen from a drone's down camera (SAR simulation)\n"
                    f"# no 'path:' line: Ultralytics then uses this file's folder, so the dataset can be moved\n"
                    f"train: images/train\nval: images/val\n"
                    f"names:\n  0: person\n")
        # Preview grid with the computed boxes, to check the labels by eye.
        tiles = []
        for img, label in previews:
            im = Image.fromarray(img)
            _, xc, yc, bw, bh = map(float, label.split())
            d = ImageDraw.Draw(im)
            d.rectangle([(xc - bw / 2) * W, (yc - bh / 2) * H, (xc + bw / 2) * W, (yc + bh / 2) * H],
                        outline=(255, 0, 0), width=4)
            tiles.append(im.resize((426, 320)))
        if tiles:
            grid = Image.new("RGB", (426 * 4, 320 * ((len(tiles) + 3) // 4)))
            for i, t in enumerate(tiles):
                grid.paste(t, ((i % 4) * 426, (i // 4) * 320))
            grid.save(f"{args.out}/preview.jpg", quality=90)
        print(f"done: {made} images in {args.out} (data.yaml, preview.jpg)")
    finally:
        if gz_proc:
            os.killpg(gz_proc.pid, 9)


if __name__ == "__main__":
    main()
