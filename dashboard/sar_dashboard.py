#!/usr/bin/env python3
"""Live SAR dashboard: streams drone coordinates, targets and fleet events to a web page.

    source /opt/ros/humble/setup.bash
    python3 ~/sar_sim/dashboard/sar_dashboard.py          # then open http://localhost:8080

Sources (each optional, the page shows what is available):
  - Gazebo pose stream /world/<world>/dynamic_pose/info (gz-transport Python bindings):
    world position of every drone model x500_dual_cam_<N>, ~30 Hz, reduced to 5 Hz for the page.
  - ROS 2 topics /sar/fleet, /sar/targets, /sar/detections (JSON strings from the coordinator and
    thermal detectors).
  - The world SDF for the hidden people (simulation ground truth) and the terrain DEM.

Endpoints: /  (page)   /events  (Server-Sent Events, JSON state 5x per second)
           /api/state  (current state as JSON)   /terrain.png  (shaded relief map)
"""
import argparse
import io
import json
import math
import os
import re
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAR = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SAR, "ros2"))
from sar_geo import GeoRef, Terrain  # noqa: E402

ROLES = {0: "search west", 1: "search east", 2: "backup", 3: "confirmation"}
MODEL_RE = re.compile(r"^x500_dual_cam_(\d+)$")
HALF = 250.0          # terrain is 500 x 500 m centred on 0,0
TRAIL_S = 1.0         # trail sample interval, s
TRAIL_MAX = 1800      # samples kept per drone (30 min at 1 Hz)


class State:
    def __init__(self, world):
        self.lock = threading.Lock()
        self.geo = GeoRef()
        self.terrain = Terrain()
        self.drones = {}          # id -> dict
        self.trails = {}          # id -> deque[(east, north)]
        self.targets = {}         # target id -> dict
        self.events = deque(maxlen=200)
        self.people = load_people(world)
        self.sources = {"gazebo": False, "ros": False}
        self.last_pose = 0.0
        self.run_id = 0           # +1 whenever Gazebo restarts: the page then clears old trails
        self.moments = []         # key events with a photo: heat detections, confirmation, close-up
        self.closeups_shown = set()
        self.confirmations = {}   # target id -> the 3 confirmation photos (thermal, RGB above, RGB face)

    def on_pose(self, name, x, y, z):
        m = MODEL_RE.match(name)
        if not m:
            return
        d = int(m.group(1))
        now = time.time()
        with self.lock:
            # Positions resuming after a gap means Gazebo was restarted: a new run. Start clean so
            # the map shows only this run's flight lines, targets and events.
            # A pause alone is not enough: Gazebo stalls for seconds in a VM. A restart respawns the
            # drones on their pads, so the drone also has to jump (> 20 m) from where it was.
            prev_pos = self.drones.get(d)
            jumped = prev_pos is not None and math.hypot(prev_pos["east"] - x, prev_pos["north"] - y) > 20.0
            if self.last_pose and now - self.last_pose > 5.0 and jumped:
                self.run_id += 1
                self.drones.clear()
                self.trails.clear()
                self.targets.clear()
                self.events.clear()
                self.moments.clear()
                self.closeups_shown.clear()
                self.confirmations.clear()
                self.events.append(dict(t=now, kind="fleet", text=f"new run #{self.run_id} (simulation restarted)"))
            self.last_pose = now
            prev = self.drones.get(d)
            lat, lon = self.geo.geo_from_enu(x, y)
            ground = self.terrain.height_amsl(x, y) - self.geo.alt0
            info = dict(id=d, role=ROLES.get(d, "drone"), east=x, north=y, alt_amsl=self.geo.alt0 + z,
                        agl=z - ground, lat=lat, lon=lon, t=now, speed=0.0, vspeed=0.0, heading=None)
            if prev is not None and now - prev["t"] > 1e-3:
                dt = now - prev["_t0"] if now - prev["_t0"] >= 0.5 else None
                if dt:                               # velocity over >= 0.5 s for a steady reading
                    de, dn, dz = x - prev["_p0"][0], y - prev["_p0"][1], z - prev["_p0"][2]
                    info["speed"] = math.hypot(de, dn) / dt
                    info["vspeed"] = dz / dt
                    info["heading"] = (math.degrees(math.atan2(de, dn)) + 360) % 360 if math.hypot(de, dn) > 0.2 else None
                    info["_t0"], info["_p0"] = now, (x, y, z)
                else:
                    for k in ("speed", "vspeed", "heading", "_t0", "_p0"):
                        info[k] = prev[k]
            else:
                info["_t0"], info["_p0"] = now, (x, y, z)
            self.drones[d] = info
            tr = self.trails.setdefault(d, deque(maxlen=TRAIL_MAX))
            if not tr or now - tr[-1][2] >= TRAIL_S:
                tr.append((round(x, 1), round(y, 1), now))
            self.last_pose = now
            self.sources["gazebo"] = True

    def on_ros(self, topic, text):
        try:
            data = json.loads(text)
        except ValueError:
            return
        now = time.time()
        with self.lock:
            self.sources["ros"] = True
            if topic == "/sar/targets":
                tid = data.get("target_id") or data.get("id")
                if tid:
                    e, n = data.get("east"), data.get("north")
                    if (e is None or n is None) and "latitude" in data:
                        e, n = self.geo.enu_from_geo(data["latitude"], data["longitude"])
                    self.targets[tid] = dict(id=tid, status=data.get("status", "?"), east=e, north=n,
                                             lat=data.get("latitude"), lon=data.get("longitude"), t=now)
                    self.events.append(dict(t=now, kind="target",
                                            text=f"{tid} {str(data.get('status', '')).upper()}"))
                    where = f"E {e:.1f} N {n:.1f}" if e is not None else ""
                    for field, yk, title in (("rgb_closeup", "yolo_above", "RGB photo from above"),
                                             ("rgb_face", "yolo_face", "RGB photo face to face")):
                        photo = data.get(field)
                        if photo and photo not in self.closeups_shown:
                            self.closeups_shown.add(photo)
                            y = data.get(yk)
                            yolo = ("" if y is None else
                                    f"YOLO person {y:.2f} · " if y > 0 else "YOLO: no person · ")
                            self.moments.append(dict(t=now, kind="closeup", photo=os.path.basename(photo),
                                                     title=f"{tid}: {title}", text=yolo + where))
                    c = self.confirmations.setdefault(tid, dict(id=tid))
                    c.update(status=data.get("status", "?"), where=where,
                             yolo_above=data.get("yolo_above"), yolo_face=data.get("yolo_face"))
                    for key, field in (("thermal", "confirm_thermal"), ("above", "rgb_closeup"),
                                       ("face", "rgb_face")):
                        if data.get(field):
                            c[key] = os.path.basename(data[field])
            elif topic == "/sar/fleet":
                fields = ", ".join(f"{k}={v}" for k, v in data.items() if k not in ("event", "utc"))
                self.events.append(dict(t=now, kind="fleet", text=f"{data.get('event', '?')}: {fields}"))
            elif topic == "/sar/detections":
                e, n = (self.geo.enu_from_geo(data["latitude"], data["longitude"])
                        if "latitude" in data else (None, None))
                pos = f" at E {e:.1f} N {n:.1f}" if e is not None else ""
                self.events.append(dict(t=now, kind="detection",
                                        text=f"detection {data.get('detection_id', '?')} by drone "
                                             f"{data.get('drone_id', '?')}{pos}, "
                                             f"{data.get('peak_temperature_c', '?')} C"))
                img = data.get("image_ref")
                drone = data.get("drone_id")
                confirm = drone == 3
                kind = "confirm" if confirm else "detection"
                # One card per kind per person: repeat sightings of the same spot (the detectors
                # report each new frame cluster) would push the RGB close-up out of the panel.
                if e is not None and any(m["kind"] == kind and m.get("e") is not None
                                         and math.hypot(m["e"] - e, m["n"] - n) < 15 for m in self.moments):
                    return
                self.moments.append(dict(
                    e=e, n=n,
                    t=now, kind="confirm" if confirm else "detection",
                    photo=os.path.basename(img) if img else None,
                    title=(f"Confirmation drone {drone} sees the person (thermal)" if confirm
                           else f"Search drone {drone} detected body heat"),
                    text=f"{data.get('peak_temperature_c', '?')} °C{pos}"))

    def snapshot(self, with_trails=False):
        now = time.time()
        with self.lock:
            drones = []
            for d in sorted(self.drones):
                info = {k: v for k, v in self.drones[d].items() if not k.startswith("_")}
                info["age"] = now - info["t"]
                drones.append(info)
            out = dict(t=now, run_id=self.run_id, drones=drones, targets=list(self.targets.values()),
                       events=list(self.events)[-40:], people=self.people, moments=self.moments[-12:],
                       confirmations=[c for c in self.confirmations.values()
                                      if c.get("thermal") or c.get("above") or c.get("face")],
                       sources=dict(self.sources, gazebo=now - self.last_pose < 3.0))
            if with_trails:
                out["trails"] = {d: [(e, n) for e, n, _ in tr] for d, tr in self.trails.items()}
                out["geo"] = dict(lat0=self.geo.lat0, lon0=self.geo.lon0,
                                  m_per_deg_lat=self.geo._m_per_deg_lat, m_per_deg_lon=self.geo._m_per_deg_lon)
            else:
                out["trail_tail"] = {d: tr[-1][:2] for d, tr in self.trails.items() if tr}
            return out


def load_people(world):
    path = os.path.expanduser(f"~/PX4-Autopilot/Tools/simulation/gz/worlds/{world}.sdf")
    if not os.path.exists(path):
        return []
    txt = re.sub(r"<!--.*?-->", "", open(path).read(), flags=re.S)     # skip disabled people
    people = []
    for inc in re.findall(r"<include>(.*?)</include>", txt, re.S):
        if "sar_person" in inc:
            name = re.search(r"<name>(.*?)</name>", inc)
            pose = re.search(r"<pose>\s*(-?[\d.]+)\s+(-?[\d.]+)", inc)
            if pose:
                people.append(dict(name=name.group(1) if name else "person",
                                   east=float(pose.group(1)), north=float(pose.group(2))))
    return people


def start_gazebo(state, world):
    try:
        from gz.msgs10.pose_v_pb2 import Pose_V
        from gz.transport13 import Node
    except ImportError as e:
        print(f"gazebo: Python bindings not available ({e}); no live positions")
        return None

    def cb(msg):
        for p in msg.pose:
            state.on_pose(p.name, p.position.x, p.position.y, p.position.z)

    node = Node()
    topic = f"/world/{world}/dynamic_pose/info"
    if not node.subscribe(Pose_V, topic, cb):
        print(f"gazebo: could not subscribe to {topic}")
    else:
        print(f"gazebo: subscribed to {topic}")
    return node      # keep a reference, or the subscription is dropped


def start_ros(state):
    try:
        import rclpy
        from std_msgs.msg import String
    except ImportError:
        print("ros: rclpy not available (source /opt/ros/humble/setup.bash); no events/targets")
        return
    rclpy.init()
    node = rclpy.create_node("sar_dashboard")
    for topic in ("/sar/fleet", "/sar/targets", "/sar/detections"):
        node.create_subscription(String, topic, lambda m, t=topic: state.on_ros(t, m.data), 50)
    threading.Thread(target=rclpy.spin, args=(node,), daemon=True).start()
    print("ros: listening to /sar/fleet, /sar/targets, /sar/detections")


def terrain_png(state):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.colors import LightSource
    from PIL import Image
    from sar_geo import DEFAULT_DEM
    h = np.array(Image.open(DEFAULT_DEM)).astype(float)
    z = (h - h.min()) / max(h.max() - h.min(), 1) * 90.0
    rgb = LightSource(azdeg=315, altdeg=40).shade(z, cmap=plt.cm.gist_earth, vert_exag=3,
                                                  blend_mode="soft", vmin=-40, vmax=110)
    buf = io.BytesIO()
    Image.fromarray((rgb[:, :, :3] * 255).astype("uint8")).save(buf, "PNG")
    return buf.getvalue()


PHOTO_DIR = os.path.join(SAR, "detections")
PHOTO_RE = re.compile(r"^[A-Za-z0-9_.-]+\.png$")


def photo_png(name, zoom):
    """A photo from the detections folder (file name only, no paths). With zoom, crop around the
    person: the detector's red box in thermal images, the yellow high-vis suit in close-ups."""
    if not PHOTO_RE.match(name):
        return None
    path = os.path.join(PHOTO_DIR, name)
    if not os.path.isfile(path):
        return None
    if not zoom:
        return open(path, "rb").read()
    import numpy as np
    from PIL import Image
    img = Image.open(path).convert("RGB")
    a = np.asarray(img).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    closeup = name.startswith("closeup")
    mask = ((r > 150) & (g > 150) & (b < 110)) if closeup else ((r > 150) & (g < 90) & (b < 90))
    W, H = img.size
    ys, xs = np.nonzero(mask)
    if not len(xs):
        cx, cy = W / 2, H / 2
    elif closeup:
        cx, cy = xs.mean(), ys.mean()
    else:                                    # the box sits left of its temperature label
        cx, cy = xs.min() + 5, ys.min() + 5
    hw = W * (0.14 if closeup else 0.12)
    hh = hw * 0.75
    # Pad with the background colour so a person at the edge of the frame still ends up centred.
    px, py = int(hw) + 1, int(hh) + 1
    padded = Image.new("RGB", (W + 2 * px, H + 2 * py), img.getpixel((W // 2, H - 1)))
    padded.paste(img, (px, py))
    cx, cy = cx + px, cy + py
    img = padded.crop((int(cx - hw), int(cy - hh), int(cx + hw), int(cy + hh)))
    img = img.resize((480, 360), Image.BILINEAR if closeup else Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def start_recorder(state, path):
    """Write every drone's position to CSV twice a second (epoch,drone,east,north,alt)."""
    def run():
        with open(path, "w") as f:
            f.write("epoch,drone,east,north,alt\n")
            while True:
                snap = state.snapshot()
                for d in snap["drones"]:
                    if d["age"] < 1.0:
                        f.write(f"{d['t']:.2f},{d['id']},{d['east']:.2f},{d['north']:.2f},"
                                f"{d['alt_amsl'] - state.geo.alt0:.2f}\n")
                f.flush()
                time.sleep(0.5)
    threading.Thread(target=run, daemon=True).start()
    print(f"recording drone positions to {path}")


def make_handler(state, page, png):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send(200, "text/html; charset=utf-8", open(page, "rb").read())
            elif self.path == "/terrain.png":
                self.send(200, "image/png", png)
            elif self.path.startswith("/photo?"):
                from urllib.parse import parse_qs, urlparse
                q = parse_qs(urlparse(self.path).query)
                body = photo_png(q.get("f", [""])[0], q.get("zoom", ["0"])[0] == "1")
                if body is None:
                    self.send(404, "text/plain", b"no such photo")
                else:
                    self.send(200, "image/png", body)
            elif self.path == "/api/state":
                self.send(200, "application/json", json.dumps(state.snapshot(True)).encode())
            elif self.path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    first = True
                    while True:
                        data = json.dumps(state.snapshot(with_trails=first))
                        self.wfile.write(f"data: {data}\n\n".encode())
                        self.wfile.flush()
                        first = False
                        time.sleep(0.2)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self.send(404, "text/plain", b"not found")
    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to view from other machines")
    ap.add_argument("--world", default="sar_mountain")
    ap.add_argument("--record", help="CSV file to record all drone positions to (for the video)")
    args = ap.parse_args()

    state = State(args.world)
    if args.record:
        start_recorder(state, args.record)
    gz_node = start_gazebo(state, args.world)  # noqa: F841  (kept alive)
    start_ros(state)
    # gz-transport and rclpy install their own signal handlers, which made the server ignore
    # SIGTERM (stop_all.sh). Set ours last, so Ctrl+C / kill always stop it.
    import signal
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: os._exit(0))
    png = terrain_png(state)
    server = ThreadingHTTPServer((args.host, args.port),
                                 make_handler(state, os.path.join(HERE, "index.html"), png))
    server.daemon_threads = True
    print(f"dashboard: http://localhost:{args.port}   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
