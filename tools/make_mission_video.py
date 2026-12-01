#!/usr/bin/env python3
"""Render a top-down map video of one SAR mission run from its logs.

Sources (all wall-clock time, so they line up):
  missions/flight_drone{0,1}_*_<stamp>.csv   search drones, t = seconds since <stamp>
  missions/plan_drone{0,1}_*.csv             planned routes (drawn faintly)
  --positions CSV                            epoch,drone,east,north,alt (dashboard --record)
  logs/coordinator.log, logs/ros2_bringup.log  events (detections, confirmations, fleet)
  gz world sdf                               hidden person positions, terrain heightmap

usage: make_mission_video.py --stamp 20261125_014610 --agl 20 --radius 120 \\
           --photos ~/sar_sim/detections --out video.mp4
       add --preview 0.5 to save a single PNG frame at 50% of the mission instead.
"""
import argparse
import csv
import datetime as dt
import glob
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import animation  # noqa: E402
from matplotlib.colors import LightSource  # noqa: E402
from PIL import Image  # noqa: E402

SAR = os.path.expanduser("~/sar_sim")
HALF = 250.0  # terrain is 500 x 500 m centred on 0,0
PADS = {0: (-4, -4), 1: (4, -4), 2: (-4, 4), 3: (4, 4)}   # centre launch site
COLORS = {0: "#1f77b4", 1: "#d62728", 2: "#2ca02c", 3: "#ff7f0e"}
ROLES = {0: "search west", 1: "search east", 2: "backup", 3: "confirmation"}
EVENT_RE = re.compile(r"FLEET|detection|CONFIRM|NOT_FOUND|not_found|takeover|failed", re.I)
POS_RE = re.compile(r"\bE\s*(-?\d+(?:\.\d+)?)\s*,?\s*N\s*(-?\d+(?:\.\d+)?)")


def load_flight(drone, stamp, start):
    files = glob.glob(f"{SAR}/missions/flight_drone{drone}_*_{stamp}.csv")
    if not files:
        return None
    t, e, n, item = [], [], [], []
    with open(files[0]) as f:
        for row in csv.DictReader(f):
            t.append(start + float(row["t"]))
            e.append(float(row["east"]))
            n.append(float(row["north"]))
            item.append(int(row["item"]))
    return dict(t=np.array(t), e=np.array(e), n=np.array(n), item=np.array(item))


def load_positions(path):
    """Position log (epoch,drone,east,north,alt) for any drones, e.g. the dashboard's
    logs/positions.csv. Used for drones without a mission flight log (2 and 3)."""
    out = {d: dict(t=[], e=[], n=[]) for d in range(4)}
    if path and os.path.exists(path):
        with open(path) as f:
            for row in csv.DictReader(f):
                d = out.setdefault(int(row["drone"]), dict(t=[], e=[], n=[]))
                d["t"].append(float(row["epoch"]))
                d["e"].append(float(row["east"]))
                d["n"].append(float(row["north"]))
    return {k: {kk: np.array(vv) for kk, vv in v.items()} for k, v in out.items()}


def load_plan(drone, agl):
    files = glob.glob(f"{SAR}/missions/plan_drone{drone}_*_{agl}m.csv")
    if not files:
        return None
    pts = np.loadtxt(files[0], delimiter=",", skiprows=1, usecols=(0, 1))
    return pts[:, 0], pts[:, 1]


def load_events(start, logs_dir):
    events = []
    for name in ("coordinator.log", "ros2_bringup.log"):
        path = os.path.join(logs_dir, name)
        if not os.path.exists(path):
            continue
        with open(path, errors="replace") as f:
            for line in f:
                m = re.search(r"\[(\d{9,}\.\d+)\]", line)
                if not m or not EVENT_RE.search(line):
                    continue
                ts = float(m.group(1))
                if ts < start:
                    continue
                text = line.split("]: ", 1)[-1].strip()
                pos = POS_RE.search(text)
                events.append(dict(t=ts, text=text, pos=(float(pos.group(1)), float(pos.group(2))) if pos else None))
    return sorted(events, key=lambda ev: ev["t"])


def load_persons():
    world = os.path.expanduser("~/PX4-Autopilot/Tools/simulation/gz/worlds/sar_mountain.sdf")
    txt = re.sub(r"<!--.*?-->", "", open(world).read(), flags=re.S)   # ignore disabled people
    persons = []
    for m in re.finditer(r"model://sar_person</uri>\s*</include>|model://sar_person</uri>(.*?)</include>", txt, re.S):
        pose = re.search(r"<pose>\s*(-?[\d.]+)\s+(-?[\d.]+)", m.group(0))
        if pose:
            persons.append((float(pose.group(1)), float(pose.group(2))))
    if not persons:  # pose may come before the uri
        for m in re.finditer(r"<include>(.*?)</include>", txt, re.S):
            if "sar_person" in m.group(1):
                pose = re.search(r"<pose>\s*(-?[\d.]+)\s+(-?[\d.]+)", m.group(1))
                if pose:
                    persons.append((float(pose.group(1)), float(pose.group(2))))
    return persons


def terrain_image():
    h = np.array(Image.open(f"{SAR}/gz/models/sar_terrain/materials/textures/heightmap.png")).astype(float)
    z = (h - h.min()) / max(h.max() - h.min(), 1) * 90.0
    ls = LightSource(azdeg=315, altdeg=40)
    return ls.shade(z, cmap=plt.cm.gist_earth, vert_exag=3, blend_mode="soft", vmin=-40, vmax=110)


def pos_at(track, t):
    """Index of the last sample at or before t, or -1."""
    return int(np.searchsorted(track["t"], t, side="right")) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stamp", help="mission start stamp, e.g. 20261125_014610 (default: latest run)")
    ap.add_argument("--positions", "--d23", dest="positions",
                    default=f"{SAR}/logs/positions.csv", help="position log of all drones (dashboard --record)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--duration", type=float, default=90.0, help="video length in seconds")
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--preview", type=float, help="save one PNG frame at this fraction (0..1) and exit")
    ap.add_argument("--agl", type=int, default=12, help="search height of the run (selects the plan files)")
    ap.add_argument("--radius", type=float, default=250.0, help="search area radius of the run, m")
    ap.add_argument("--title", default="SAR mission: 4 drones")
    ap.add_argument("--persons", help="hidden people as 'E,N;E,N' (default: read from the world file)")
    ap.add_argument("--logs", default=f"{SAR}/logs", help="folder with coordinator.log and ros2_bringup.log")
    ap.add_argument("--photos", help="folder with det_<id>.png / closeup_*.png of this run: shown as they are taken")
    args = ap.parse_args()

    if not args.stamp:
        logs = sorted(glob.glob(f"{SAR}/missions/flight_drone0_*.csv"), key=os.path.getmtime)
        if not logs:
            raise SystemExit("no flight logs in ~/sar_sim/missions")
        args.stamp = "_".join(os.path.basename(logs[-1])[:-4].split("_")[-2:])
        print(f"latest run: {args.stamp}")
    start = dt.datetime.strptime(args.stamp, "%Y%m%d_%H%M%S").timestamp()
    tracks = {d: load_flight(d, args.stamp, start) for d in (0, 1)}
    for d, tr in load_positions(args.positions).items():
        if tracks.get(d) is None and len(tr["t"]):
            tracks[d] = tr
    plans = {d: load_plan(d, args.agl) for d in (0, 1)}
    # Mission items = takeoff + speed + plan waypoints (the last is home) + land.
    totals = {d: (len(plans[d][0]) + 1 if plans[d] is not None else 0) for d in (0, 1)}  # = last item index
    events = load_events(start, args.logs)
    persons = ([tuple(map(float, p.split(","))) for p in args.persons.split(";")]
               if args.persons else load_persons())

    ends = [tr["t"][-1] for tr in tracks.values() if tr is not None and len(tr["t"])]
    end = max(ends + [ev["t"] for ev in events]) + 5
    n_frames = 1 if args.preview is not None else max(2, int(args.duration * args.fps))
    times = [start + args.preview * (end - start)] if args.preview is not None else np.linspace(start, end, n_frames)
    speedup = (end - start) / args.duration

    # Trails: subsample dense search-drone logs to ~2 Hz to keep drawing fast.
    trail = {}
    for d, tr in tracks.items():
        if tr is None or not len(tr["t"]):
            continue
        keep = np.r_[True, np.diff(np.floor(tr["t"] * 2)) > 0]
        trail[d] = {k: v[keep] for k, v in tr.items()}

    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor="#111418")
    ax = fig.add_axes([0.01, 0.02, 0.555, 0.96])
    ax.imshow(terrain_image(), extent=(-HALF, HALF, -HALF, HALF), origin="upper", zorder=0)
    ax.add_patch(plt.Circle((0, 0), args.radius, fill=False, ls="--", lw=1, ec="white", alpha=0.6, zorder=1))
    ax.axvline(0, color="white", lw=0.8, alpha=0.4, ls=":", zorder=1)
    for d, plan in plans.items():
        if plan is not None:
            ax.plot(*plan, color=COLORS[d], lw=0.7, alpha=0.35, zorder=2)
    for d in PADS:
        ax.add_patch(plt.Rectangle((PADS[d][0] - 2, PADS[d][1] - 2), 4, 4,
                                   color=COLORS[d], alpha=0.8, zorder=3))
    hidden = [ax.plot(e, n, "o", ms=13, mfc="none", mec="white", mew=1.5, alpha=0.7, zorder=4)[0]
              for e, n in persons]
    found = [ax.plot(e, n, "*", ms=22, color="#ffeb3b", mec="black", visible=False, zorder=9)[0]
             for e, n in persons]
    det_marks = ax.scatter([], [], marker="X", s=90, c="#ff1744", edgecolors="white", zorder=8)
    lines, dots, labels = {}, {}, {}
    for d in COLORS:
        lines[d], = ax.plot([], [], color=COLORS[d], lw=2, alpha=0.9, zorder=5)
        dots[d], = ax.plot([], [], "o", ms=10, color=COLORS[d], mec="white", mew=1.5, zorder=7)
        labels[d] = ax.text(0, 0, str(d), color="white", fontsize=9, weight="bold", zorder=7,
                            ha="center", va="center")
    ax.set_xlim(-HALF, HALF)
    ax.set_ylim(-HALF, HALF)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.text(0, HALF - 12, "N", color="white", ha="center", fontsize=12, weight="bold")

    tx = dict(transform=fig.transFigure, color="#e8eaed", family="DejaVu Sans")
    fig.text(0.59, 0.93, args.title, fontsize=17, weight="bold", **tx)
    clock = fig.text(0.59, 0.86, "", fontsize=13, **tx)
    status = [fig.text(0.59, 0.77 - 0.055 * d, "", fontsize=12, **tx) for d in COLORS]
    for d in COLORS:
        fig.patches.append(plt.Circle((0.582, 0.783 - 0.055 * d), 0.006, color=COLORS[d],
                                      transform=fig.transFigure, figure=fig))
    found_txt = fig.text(0.59, 0.50, "", fontsize=13, weight="bold", **tx)
    fig.text(0.59, 0.44, "Events", fontsize=12, weight="bold", **tx)
    ev_txt = fig.text(0.59, 0.42, "", fontsize=9.5, va="top", **tx)
    n_event_lines = 8

    # Photo panel: the first search-drone thermal detection, the confirmation drone's thermal
    # sighting and its colour close-up, each appearing when it was taken.
    photos = []      # (time, axes)
    if args.photos and os.path.isdir(args.photos):
        n_event_lines = 5
        slots = [("search drone: thermal", None), ("drone 3: thermal", None), ("drone 3: close-up", None)]
        for ev in events:
            m = re.search(r"NEW detection (D(\d+)-\d+)", ev["text"])
            if m:
                k = 1 if int(m.group(2)) == 3 else 0
                if slots[k][1] is None:
                    slots[k] = (slots[k][0], (ev["t"], os.path.join(args.photos, f"det_{m.group(1)}.png")))
            m = re.search(r"close-up saved to (\S+\.png)", ev["text"])
            if m and slots[2][1] is None:
                slots[2] = (slots[2][0], (ev["t"], os.path.join(args.photos, os.path.basename(m.group(1)))))
        w = 0.125
        h = w * 12.8 / 7.2 * 0.75
        for i, (title, item) in enumerate(slots):
            if item is None or not os.path.exists(item[1]):
                continue
            img = Image.open(item[1]).convert("RGB")
            a = np.asarray(img).astype(int)
            r, g, b = a[..., 0], a[..., 1], a[..., 2]
            if "closeup" in item[1]:
                mask = (r > 150) & (g > 150) & (b < 110)    # the person's yellow high-vis suit
                half = 0.12
            else:
                mask = (r > 150) & (g < 90) & (b < 90)      # the detector's red box and label
                half = 0.09
            W, H = img.size
            ys, xs = np.nonzero(mask)
            if not len(xs):
                cx, cy = W / 2, H / 2
            elif "closeup" in item[1]:
                cx, cy = xs.mean(), ys.mean()
            else:                                           # the box is left of its temperature label
                cx, cy = xs.min() + 5, ys.min() + 5
            hw, hh = W * half, W * half * 0.75              # keep a 4:3 crop around the person
            cx, cy = min(max(cx, hw), W - hw), min(max(cy, hh), H - hh)
            img = img.crop((int(cx - hw), int(cy - hh), int(cx + hw), int(cy + hh)))
            pax = fig.add_axes([0.59 + i * (w + 0.01), 0.06, w, h])
            pax.imshow(img, interpolation="bilinear" if "closeup" in item[1] else "nearest")
            pax.set_xticks([])
            pax.set_yticks([])
            for s in pax.spines.values():
                s.set_color("#ffeb3b")
            pax.set_title(title, color="#e8eaed", fontsize=9)
            pax.set_visible(False)
            photos.append((item[0], pax))
    fig.text(0.59, 0.015, "o hidden person   * confirmed   X detected   lines: flown (faint: planned)",
             fontsize=9, alpha=0.75, **tx)

    def draw(i):
        t = times[i]
        clock.set_text(f"{dt.datetime.fromtimestamp(t):%H:%M:%S}   mission time "
                       f"{int(t - start) // 60:02d}:{int(t - start) % 60:02d}   (x{speedup:.0f} speed)")
        for d in COLORS:
            tr = trail.get(d)
            k = pos_at(tr, t) if tr is not None else -1
            if k < 0:
                e, n = PADS[d]
                lines[d].set_data([], [])
            else:
                e, n = tr["e"][k], tr["n"][k]
                lines[d].set_data(tr["e"][:k + 1], tr["n"][:k + 1])
            dots[d].set_data([e], [n])
            labels[d].set_position((e, n))
            extra = ""
            full = tracks.get(d)
            if d in (0, 1) and full is not None and pos_at(full, t) >= 0:
                extra = f"   waypoint {full['item'][pos_at(full, t)]}/{totals[d]}"
            # Latest fleet state of this drone, from the coordinator's FLEET events so far.
            state = ""
            for ev in events:
                if ev["t"] > t or "FLEET" not in ev["text"]:
                    continue
                x = ev["text"]
                if f"search_drone_failed: drone={d}," in x:
                    state = "BATTERY FAILED, landed" if "HOLD" in x or "LAND" in x else "FAILED"
                elif d == 2 and "takeover_started" in x:
                    state = "taking over search"
                elif f"search_drone_recalled: drone={d}," in x or (d == 2 and "backup_recalled" in x):
                    state = "person found: going home"
                elif f"search_drone_landed: drone={d}," in x or (d == 2 and "takeover_finished" in x):
                    state = "landed on pad"
            if state:
                extra = f"   {state}"
            status[d].set_text(f"drone {d}  {ROLES[d]:<13}{extra}")
        past = [ev for ev in events if ev["t"] <= t]
        # Targets (people) as the coordinator sees them: "Tn UNCONFIRMED: new target ... at E x N y",
        # then "Tn CONFIRMED: ..." (the confirmation lines carry no position, so match by target id).
        targets, confirmed = {}, set()
        for ev in past:
            m = re.match(r"(T\d+) (UNCONFIRMED|CONFIRMED):", ev["text"])
            if m and m.group(2) == "UNCONFIRMED" and "new target" in ev["text"] and ev["pos"]:
                targets[m.group(1)] = ev["pos"]
            elif m and m.group(2) == "CONFIRMED":
                confirmed.add(m.group(1))
        dets = list(targets.values())
        det_marks.set_offsets(np.array(dets) if dets else np.empty((0, 2)))
        conf_pos = [targets[k] for k in confirmed if k in targets]
        n_conf = 0
        for j, (pe, pn) in enumerate(persons):
            conf = any(np.hypot(e - pe, n - pn) < 15 for e, n in conf_pos)
            found[j].set_visible(conf)
            hidden[j].set_alpha(0.25 if conf else 0.7)
            n_conf += conf
        found_txt.set_text(f"People detected: {len(dets)}    Confirmed: {n_conf} of {len(persons)}")
        ev_txt.set_text("\n".join(f"{dt.datetime.fromtimestamp(ev['t']):%H:%M:%S}  {ev['text'][:58]}"
                                  for ev in past[-n_event_lines:]))
        for t_photo, pax in photos:
            pax.set_visible(t >= t_photo)
        return []

    if args.preview is not None:
        draw(0)
        fig.savefig(args.out, facecolor=fig.get_facecolor())
        print(f"preview saved: {args.out}")
        return

    anim = animation.FuncAnimation(fig, draw, frames=len(times), blit=False)
    try:
        import imageio_ffmpeg
        plt.rcParams["animation.ffmpeg_path"] = imageio_ffmpeg.get_ffmpeg_exe()
        writer = animation.FFMpegWriter(fps=args.fps, bitrate=4000, codec="libx264",
                                        extra_args=["-pix_fmt", "yuv420p"])
    except ImportError:
        args.out = os.path.splitext(args.out)[0] + ".gif"
        writer = animation.PillowWriter(fps=args.fps)
    anim.save(args.out, writer=writer, savefig_kwargs={"facecolor": fig.get_facecolor()},
              progress_callback=lambda i, n: print(f"frame {i}/{n}", flush=True) if i % 200 == 0 else None)
    print(f"video saved: {args.out}  ({len(times)} frames, {args.duration:.0f} s, x{speedup:.0f} speed)")


if __name__ == "__main__":
    main()
