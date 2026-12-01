#!/usr/bin/env python3
"""Detailed final presentation of the SAR project (16:9, python-pptx), Tuwaiq colours.

    python3 ~/sar_sim/docs/build_final_deck.py
    -> ~/sar_sim/docs/SAR_final_presentation.pptx (+ .pdf with LibreOffice)

Images come from docs/deck_images (newest run's photos first, older ones as fallback).
Team, instructor, links and YOLO numbers come from build_poster.py.
"""
import os
import subprocess

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

import build_poster as bp

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, "deck_images")
OUT = os.path.join(HERE, "SAR_final_presentation.pptx")

DARK = RGBColor(0x22, 0x12, 0x5C)      # dark purple: title/closing slides, headings
PURPLE = RGBColor(0x4F, 0x28, 0xB5)    # Tuwaiq purple
TEAL = RGBColor(0x66, 0xF0, 0xCF)      # Tuwaiq teal (on dark backgrounds)
TEAL_D = RGBColor(0x14, 0x9E, 0x7E)    # readable teal on white
HEAT = RGBColor(0xF2, 0x76, 0x2E)      # thermal / detection accent
OK = RGBColor(0x1E, 0x9E, 0x55)        # YOLO / confirmed
INK = RGBColor(0x1E, 0x1B, 0x2E)
MUTED = RGBColor(0x5E, 0x5A, 0x73)
SKY = RGBColor(0xF2, 0xF2, 0xF9)       # light card
LINE = RGBColor(0xDC, 0xDA, 0xEA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
SOFT = RGBColor(0xD9, 0xD3, 0xF2)      # body text on dark
ROLE = [RGBColor(0x4C, 0x9B, 0xFF), RGBColor(0xFF, 0x5D, 0x5D), RGBColor(0x3C, 0xCF, 0x7A), RGBColor(0xFF, 0xA5, 0x3D)]
HEAD, BODY = "Arial", "Arial"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


# ------------------------------------------------------------------ helpers
def bg(slide, color):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = color


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, name=None):
    """runs: str, or list of paragraphs; a paragraph is str or list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        segs = para if isinstance(para, list) else [(para, {})]
        for seg, o in segs:
            r = p.add_run()
            r.text = seg
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", bold)
            r.font.name = o.get("font", font)
            r.font.color.rgb = o.get("color", color)
        p.space_after = Pt(6)
    return tb


def bullets(slide, x, y, w, h, items, size=16, color=INK, gap=8, mark=PURPLE):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        head, rest = it if isinstance(it, tuple) else (None, it)
        r0 = p.add_run()
        r0.text = "■  "
        r0.font.size, r0.font.color.rgb, r0.font.name = Pt(size * 0.6), mark, BODY
        if head:
            r = p.add_run()
            r.text = head + " "
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), True, color, BODY
        r = p.add_run()
        r.text = rest
        r.font.size, r.font.color.rgb, r.font.name = Pt(size), color, BODY
        p.space_after = Pt(gap)
    return tb


def box(slide, x, y, w, h, fill=SKY, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1.5)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.shadow.inherit = False
    return s


def badge(slide, x, y, d, label, fill=PURPLE, size=16, tc=WHITE):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), True, tc, BODY
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c


def img_path(*names):
    for nm in names:
        p = nm if os.path.isabs(nm) else os.path.join(IMG, nm)
        if os.path.isfile(p):
            return p
    return None


def picture(slide, names, x, y, w=None, h=None, frame=True, crop=None):
    """Picture from the first existing file in `names`. With both w and h, the image is
    cropped (centred) to fill exactly that box."""
    names = [names] if isinstance(names, str) else names
    path = img_path(*names)
    if path is None:
        box(slide, x, y, w or 4, h or 3, fill=SKY)
        text(slide, x, y + (h or 3) / 2 - 0.2, w or 4, 0.4, f"[{names[0]} missing]", 12, MUTED, align=PP_ALIGN.CENTER)
        return None
    if w and h:
        from PIL import Image
        iw, ih = Image.open(path).size
        pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
        target, actual = w / h, iw / ih
        if actual > target:                       # too wide: crop left/right
            cut = (1 - target / actual) / 2
            pic.crop_left = pic.crop_right = cut
        else:                                     # too tall: crop top/bottom
            cut = (1 - actual / target) / 2
            pic.crop_top = pic.crop_bottom = cut
    else:
        kw = {}
        if w:
            kw["width"] = Inches(w)
        if h:
            kw["height"] = Inches(h)
        pic = slide.shapes.add_picture(path, Inches(x), Inches(y), **kw)
    if frame:
        pic.line.color.rgb = frame if isinstance(frame, RGBColor) else LINE
        pic.line.width = Pt(2 if isinstance(frame, RGBColor) else 1)
    return pic


def caption(slide, x, y, w, t, color=MUTED, size=11.5, align=PP_ALIGN.LEFT):
    text(slide, x, y, w, 0.5, t, size, color, align=align)


def title(slide, t, kicker=None, dark=False):
    if kicker:
        text(slide, 0.6, 0.38, 9, 0.35, kicker.upper(), 12, TEAL if dark else PURPLE, bold=True)
    text(slide, 0.6, 0.66, 12.1, 0.9, t, 32, WHITE if dark else DARK, bold=True, font=HEAD, name="Title")
    bar = box(slide, 0.6, 1.42, 0.9, 0.06, fill=TEAL if dark else PURPLE, shape=MSO_SHAPE.RECTANGLE)
    return bar


def footer(slide, n, dark=False):
    c = RGBColor(0xA9, 0xA2, 0xC9) if dark else MUTED
    text(slide, 0.6, 7.02, 9, 0.3, "Autonomous Multi-UAV Search and Rescue  ·  PX4 SITL · Gazebo Harmonic · "
         "ROS 2 Humble · YOLOv8n", 10, c)
    text(slide, 12.2, 7.02, 0.6, 0.3, str(n), 10, c, align=PP_ALIGN.RIGHT)


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def arrow(slide, x1, y1, x2, y2, label=None, lx=None, ly=None, color=MUTED, lw=2.6):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(1.75)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    if label:
        text(slide, lx, ly, lw, 0.3, label, 11, MUTED, align=PP_ALIGN.CENTER)


n = 0


def new(dark=False):
    global n
    n += 1
    s = prs.slides.add_slide(BLANK)
    bg(s, DARK if dark else WHITE)
    return s


YC = bp.YOLO_CONF
THERMAL = ["thermal_new.png", "thermal_zoom.png"]
ABOVE = ["above_yolo.png", "closeup_zoom.png"]
FACE = ["face_yolo.png", "closeup_zoom.png"]
DASH = ["dashboard_new.png", "dashboard.png"]
MAP = ["map_new.png", "map_final.png"]

# ================================================================== 1 · title
s = new(dark=True)
picture(s, MAP, 7.1, 0.0, 6.233, 7.5, frame=False)
box(s, 7.05, 0, 0.12, 7.5, fill=TEAL, shape=MSO_SHAPE.RECTANGLE)
logo = box(s, 0.6, 0.55, 2.55, 0.72, fill=PURPLE)
picture(s, "tuwaiq_logo.png", 0.68, 0.6, w=2.4, frame=False)
text(s, 0.7, 1.75, 6.0, 0.4, "UAV FINAL PROJECT  ·  AUTONOMOUS MISSION IN SIMULATION", 13, TEAL, bold=True)
text(s, 0.7, 2.2, 6.3, 1.7, [[("Autonomous Multi-UAV", {"color": TEAL})], "Search and Rescue"], 34, WHITE,
     bold=True, font=HEAD)
text(s, 0.7, 4.05, 6.0, 1.2, "Four drones find a missing person in the mountains by body heat, confirm the find "
     "with a thermal photo, two RGB photos and a YOLO person detector, and replace a failed drone, with no pilot.",
     16, SOFT)
text(s, 0.7, 5.45, 6.2, 0.4, "Team", 12, TEAL, bold=True)
text(s, 0.7, 5.75, 6.2, 0.4, "   ·   ".join(bp.TEAM_MEMBERS), 15, WHITE, bold=True)
text(s, 0.7, 6.25, 6.2, 0.4, [[("Instructor  ", {"color": TEAL, "size": 12}), (bp.INSTRUCTOR, {"bold": True})]], 15,
     WHITE)
notes(s, "Introduce the team and the project in one sentence: a fully autonomous team of four simulated drones that "
         "searches a mountain area, detects a missing person by body heat, confirms the find with three photos and "
         "a YOLO model, and copes with a drone failure. The picture is the top-down replay of one of our runs.")

# ================================================================== 2 · agenda
s = new()
title(s, "Agenda", "Overview")
agenda = [("Project idea", "problem, our idea, how it differs"),
          ("Drone and world", "X500 with three cameras, mountain world"),
          ("Sensors, ROS 2", "thermal + 2 RGB cameras, live topics"),
          ("Integration", "Gazebo, PX4, ROS 2, coordinator, dashboard"),
          ("Control", "search plan, missions, backup, recall"),
          ("Confirmation", "thermal, photo from above, face to face"),
          ("YOLO detector", "training, results, use in the mission"),
          ("Demonstration", "mission walk-through, results, dashboard"),
          ("Challenges", "what went wrong, how we fixed it, next steps")]
for i, (h_, d) in enumerate(agenda):
    col, row = i % 3, i // 3
    x, y = 0.6 + col * 4.1, 1.9 + row * 1.6
    box(s, x, y, 3.85, 1.35, fill=SKY)
    badge(s, x + 0.25, y + 0.33, 0.68, str(i + 1), PURPLE, 18)
    text(s, x + 1.12, y + 0.28, 2.65, 0.4, h_, 16, DARK, bold=True)
    text(s, x + 1.12, y + 0.7, 2.6, 0.6, d, 12.5, MUTED)
footer(s, n)
notes(s, "The talk follows the grading criteria: idea, drone and world, sensors, integration, control, then the new "
         "confirmation drone and YOLO model, the live demonstration and the challenges.")

# ================================================================== 3 · problem and idea
s = new()
title(s, "The problem and our idea", "1 · Project idea")
box(s, 0.6, 1.8, 5.9, 4.95, fill=SKY)
text(s, 0.95, 2.05, 5.3, 0.45, "The problem", 21, DARK, bold=True)
bullets(s, 0.95, 2.7, 5.3, 4.0, [
    ("Time is critical.", "A missing hiker's survival odds fall fast; mountain searches on foot take hours."),
    ("Hard terrain.", "Steep slopes and ridges make low, safe flying and line of sight difficult."),
    ("One drone is fragile.", "A single piloted drone covers little ground and the search stops when its battery runs out."),
    ("False alarms cost time.", "Warm rocks or animals can send rescuers to the wrong place, so every find must be checked."),
], 15)
text(s, 6.95, 1.8, 5.8, 0.45, "Our idea: a drone team with roles", 21, DARK, bold=True)
roles = [("Search west", "Thermal sweeps, terrain-following at 20 m"),
         ("Search east", "Thermal sweeps, terrain-following at 20 m"),
         ("Backup", "Takes over a failed drone's remaining sweeps"),
         ("Confirmation", "Thermal + 2 RGB photos of each find, checked by YOLO")]
for i, (r, desc) in enumerate(roles):
    yy = 2.45 + i * 1.08
    badge(s, 6.95, yy, 0.7, str(i), ROLE[i], 18)
    text(s, 7.85, yy + 0.02, 4.9, 0.35, f"Drone {i} · {r}", 16, INK, bold=True)
    text(s, 7.85, yy + 0.38, 4.9, 0.35, desc, 14, MUTED)
footer(s, n)
notes(s, "Explain the problem: finding a missing person in mountains is slow and dangerous, and false alarms waste "
         "rescue time. Our idea is a team of four drones with fixed roles: two search in parallel, one stands by as "
         "a backup, one confirms every find with three photos and a YOLO person detector.")

# ================================================================== 4 · how it differs
s = new()
title(s, "How it differs from similar solutions", "1 · Project idea")
cols = [("Typical drone search", ["One drone, manual pilot or fixed grid", "Operator watches the video to spot people",
                                   "Flat-altitude flight plan", "Mission ends if the drone fails",
                                   "A find is reported but not checked"], MUTED, SKY),
        ("Our system", ["Four drones, fully autonomous from takeoff to landing",
                        "Thermal detector reports the person's GPS position",
                        "Terrain-following at 20 m above ground on a mountain",
                        "Backup drone resumes from the failed drone's last waypoint",
                        "Confirmation drone: thermal + photo from above + face-to-face photo",
                        "Our own YOLOv8n model checks the RGB photos for a person",
                        "Search stops and all drones fly home once the person is found"],
         DARK, RGBColor(0xEE, 0xE9, 0xFB))]
for i, (h_, items, hc, fill) in enumerate(cols):
    x = 0.6 + i * 6.2
    box(s, x, 1.8, 5.9, 4.95, fill=fill)
    text(s, x + 0.35, 2.05, 5.2, 0.45, h_, 21, hc, bold=True)
    bullets(s, x + 0.35, 2.7, 5.25, 4.0, items, 15, gap=6, mark=MUTED if i == 0 else PURPLE)
footer(s, n)
notes(s, "Compare with the usual approach: one drone, a human watching a video feed, a flat flight plan. Ours is "
         "autonomous end to end, follows the terrain, locates the person automatically, survives a drone failure, "
         "and checks every find with a second drone and a neural network before reporting it confirmed.")

# ================================================================== 5 · drone and world
s = new()
title(s, "Drone model and world", "2 · Drone and world model")
picture(s, ["world_wide.png", "front_view.png"], 0.6, 1.8, 5.9, 4.42)
caption(s, 0.6, 6.3, 5.9, "Front camera of a search drone over the mountain; the launch site is in the valley.")
bullets(s, 6.9, 1.85, 5.9, 5.0, [
    ("Drone:", "PX4 X500 quadcopter (x500_dual_cam) with a thermal camera, a down RGB camera and a front RGB "
               "camera, flown by PX4 SITL; 4 instances, one per role."),
    ("World:", "500 × 500 m heightmap mountain, 90 m of relief, real GPS origin (Riyadh, 600 m AMSL)."),
    ("Launch site:", "four 3 × 3 m pads 8 m apart in the centre, each levelled on the slope so every drone spawns flat."),
    ("Missing person:", "Rescue Randy model with a 37 °C thermal signature, hidden about 99 m from the launch site."),
    ("Spawning:", "start_drones.sh starts Gazebo and 4 PX4 SITL instances; all report level and ready."),
], 15)
footer(s, n)
notes(s, "Show the drone and world live in Gazebo if possible. Points: modified X500 with three sensors, heightmap "
         "terrain with a real GPS reference, four levelled pads (the slope tipped drones over before), and a person "
         "model that is warm in the thermal camera.")

# ================================================================== 6 · sensors and ROS 2
s = new()
title(s, "Onboard sensors and live ROS 2 data", "3 · ROS 2 sensor node")
rows = [("Thermal camera", "320 × 240 · 0.01 K per count", "Finds body heat; the detector node computes the person's GPS", HEAT),
        ("Down RGB camera", "1280 × 960 · looks down", "Photo of the person from directly above (YOLO)", PURPLE),
        ("Front RGB camera", "1280 × 960 · looks ahead", "Face-to-face photo of the person (YOLO)", TEAL_D)]
for i, (nm, spec, role, c) in enumerate(rows):
    yy = 1.8 + i * 1.0
    box(s, 0.6, yy, 6.3, 0.86, fill=SKY)
    badge(s, 0.8, yy + 0.15, 0.56, str(i + 1), c, 14)
    text(s, 1.55, yy + 0.09, 5.2, 0.35, [[(nm, {"bold": True}), ("   " + spec, {"color": MUTED, "size": 12.5})]], 15)
    text(s, 1.55, yy + 0.46, 5.2, 0.35, role, 13, INK)
text(s, 0.6, 4.9, 6.3, 0.35, "Data path", 16, DARK, bold=True)
text(s, 0.6, 5.3, 6.3, 1.5, "Gazebo sensor  →  ros_gz_bridge  →  /droneN/thermal_camera/image_raw  →  "
     "thermal_detector (ROS 2 node, one per drone)  →  /sar/detections (JSON: GPS, temperature, image)  →  "
     "sar_coordinator  →  /sar/targets", 13, INK)
picture(s, THERMAL, 7.3, 1.8, 1.75, 1.31, frame=HEAT)
picture(s, ABOVE, 9.2, 1.8, 1.75, 1.31, frame=OK)
picture(s, FACE, 11.1, 1.8, 1.75, 1.31, frame=OK)
caption(s, 7.3, 3.17, 1.75, "Thermal (drone 3)", size=10.5)
caption(s, 9.2, 3.17, 1.75, f"From above · YOLO {YC['above']:.2f}", size=10.5)
caption(s, 11.1, 3.17, 1.75, f"Face to face · YOLO {YC['face']:.2f}", size=10.5)
picture(s, "cameras_grid.png", 8.75, 3.75, h=3.05)
text(s, 7.3, 3.85, 1.35, 2.5, "All 4 drones × 4 camera feeds at one moment", 11, MUTED)
footer(s, n)
notes(s, "Explain each sensor's role. Show live ROS 2 data: ros2 topic list | grep drone0, "
         "ros2 topic hz /drone0/thermal_camera/image_raw, ros2 topic echo /sar/detections, and the dashboard. "
         "Cameras are bridged lazily: Gazebo only renders a camera while a node reads it, which keeps the "
         "simulation fast enough in a VM.")

# ================================================================== 7 · integration
s = new()
title(s, "System integration", "4 · System integration")


def node(x, y, w, h, t1, t2, fill, tc=WHITE):
    box(s, x, y, w, h, fill=fill)
    text(s, x + 0.15, y + 0.12, w - 0.3, 0.4, t1, 15, tc, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + 0.15, y + 0.5, w - 0.3, h - 0.55, t2, 12, tc, align=PP_ALIGN.CENTER)


node(0.6, 1.9, 3.0, 1.25, "Gazebo Harmonic", "world, physics, 12 cameras", DARK)
node(5.15, 1.9, 3.0, 1.25, "PX4 SITL × 4", "flight control, failsafes", DARK)
node(9.75, 1.9, 3.0, 1.25, "Mission scripts", "sar_mission.py × 2 (pymavlink)", PURPLE)
node(0.6, 4.3, 3.0, 1.25, "ros_gz_bridge", "camera topics into ROS 2", PURPLE)
node(5.15, 4.3, 3.0, 1.25, "thermal_detector × 4", "ROS 2 nodes → /sar/detections", HEAT)
node(9.75, 4.3, 3.0, 1.25, "sar_coordinator", "targets, YOLO check, backup, recall", HEAT)
node(5.15, 5.95, 3.0, 0.85, "Live dashboard", "web page, port 8080", RGBColor(0x37, 0x41, 0x51))
node(9.75, 5.95, 3.0, 0.85, "YOLOv8n (ONNX)", "person in the RGB photos", OK)
arrow(s, 3.6, 2.52, 5.15, 2.52, "motors ⇄ sensors", 3.1, 2.12)
arrow(s, 9.75, 2.52, 8.15, 2.52, "MAVLink missions", 7.65, 2.12)
arrow(s, 2.1, 3.15, 2.1, 4.3, "images", 2.2, 3.55, lw=1.2)
arrow(s, 3.6, 4.92, 5.15, 4.92)
arrow(s, 8.15, 4.92, 9.75, 4.92, "detections", 7.65, 4.52)
arrow(s, 11.25, 4.3, 7.4, 3.15, "MAVLink: sorties, takeover, recall", 9.6, 3.45)
arrow(s, 9.75, 5.3, 8.15, 6.2)
arrow(s, 11.25, 5.55, 11.25, 5.95)
footer(s, n)
notes(s, "Walk the arrows: Gazebo simulates the world and sensors; PX4 SITL flies each drone; the mission scripts "
         "and the coordinator command PX4 over MAVLink; camera images reach ROS 2 through ros_gz_bridge; the "
         "detectors publish detections; the coordinator turns them into actions and runs the YOLO model on drone 3's "
         "RGB photos; the dashboard shows everything live.")

# ================================================================== 8 · autonomous control
s = new()
title(s, "Autonomous control", "5 · Autonomous control")
picture(s, "plan.png", 0.6, 1.8, h=4.95)
bullets(s, 6.0, 1.85, 6.8, 5.0, [
    ("Search plan:", "north–south sweep lines 36 m apart (thermal swath ≈ 47 m at 20 m above ground); every "
                     "waypoint at terrain height + 20 m, climbs and descents limited to 80 % of PX4's limits."),
    ("Missions:", "sar_mission.py uploads the plan to PX4, arms, starts from item 0, flies at 10 m/s and lands on the pad."),
    ("Confirmation:", "about 1 s after a detection the coordinator launches drone 3: transit at 35 m, photos of the "
                      "person, back to its pad; new finds join its trip in the air."),
    ("Backup:", "a failsafe, lost link or early disarm hands the remaining waypoints to drone 2 (transit 28 m)."),
    ("Stop when found:", "the search drones get a terrain-following route home and land."),
    ("Height layers:", "search 20 m, backup 28 m, confirmation 35 m above ground keep the drones apart."),
], 14, gap=6)
footer(s, n)
notes(s, "The picture is drone 0's planned route over the terrain. Explain the control chain: plan, upload, arm, "
         "mission, land, and the behaviours the coordinator adds: confirmation, backup takeover, recall.")

# ================================================================== 9 · confirmation drone
s = new()
title(s, "Confirmation drone: 1 thermal + 2 RGB photos", "6 · Confirmation drone")
seq = [("Transit", "35 m above ground to the person's GPS"),
       ("Above", "descend to 10 m, hover 10 s: thermal + down RGB photo"),
       ("Face to face", "drop to 3 m, 7 m beside the person, turn to face them, hold 6 s: front RGB photo"),
       ("Decide", "thermal + YOLO person = confirmed; then climb and fly home")]
for i, (h_, d) in enumerate(seq):
    x = 0.6 + i * 3.1
    box(s, x, 1.8, 2.9, 1.45, fill=SKY)
    badge(s, x + 0.2, 1.95, 0.5, str(i + 1), PURPLE, 14)
    text(s, x + 0.85, 1.98, 1.95, 0.4, h_, 16, DARK, bold=True)
    text(s, x + 0.2, 2.5, 2.55, 0.75, d, 12, INK)
ph = [(THERMAL, "Thermal camera: body heat", HEAT), (ABOVE, f"Down RGB from above · YOLO person {YC['above']:.2f}", OK),
      (FACE, f"Front RGB face to face · YOLO person {YC['face']:.2f}", OK)]
for i, (nm, cap, col) in enumerate(ph):
    x = 0.6 + i * 4.12
    picture(s, nm, x, 3.5, 3.9, 2.9, frame=col)
    caption(s, x, 6.48, 3.9, cap, col if col != HEAT else HEAT, 12.5, PP_ALIGN.CENTER)
footer(s, n)
notes(s, "New behaviour: the confirmation drone now takes three photos of every find. From 10 m it sees the "
         "person's body heat and takes an RGB photo from directly above. Then it drops to 3 m above the ground, 7 m "
         "beside the person, on the side where the camera ends up closest to eye level, turns to face them and only "
         "takes the front-camera photo once it is in place and within 10 degrees of the person.")

# ================================================================== 10 · YOLO model
s = new()
title(s, "Our YOLOv8n person detector", "7 · YOLO")
bullets(s, 0.6, 1.85, 5.2, 3.0, [
    ("Data:", "800 images from the simulator's down camera, auto-labelled from the person's true position."),
    ("Split:", "678 training, 122 validation images; one class: person."),
    ("Training:", "YOLOv8n, 50 epochs, batch 16, 640 px, AdamW, Tesla T4 GPU."),
    ("Model:", "6.5 MB; exported to ONNX and run on the CPU with onnxruntime (about 0.1 s per photo)."),
], 14.5, gap=7)
mets = [("99.9%", "precision"), ("100%", "recall"), ("100%", "mAP50"), ("79.9%", "mAP50-95")]
for i, (v, lab) in enumerate(mets):
    x = 0.6 + (i % 2) * 2.62
    y = 4.55 + (i // 2) * 1.12
    box(s, x, y, 2.45, 0.98, fill=PURPLE if i % 3 == 0 else DARK)
    text(s, x, y + 0.1, 2.45, 0.5, v, 26, TEAL, bold=True, align=PP_ALIGN.CENTER)
    text(s, x, y + 0.62, 2.45, 0.3, lab, 12, WHITE, align=PP_ALIGN.CENTER)
picture(s, ["yolo_val.png"], 6.15, 1.8, 3.4, 2.6)
caption(s, 6.15, 4.45, 3.4, "Validation images: predicted boxes and confidence")
picture(s, ["yolo_curves.png"], 9.75, 1.8, 3.0, 2.6)
caption(s, 9.75, 4.45, 3.0, "mAP50-95 rising over the 50 epochs")
box(s, 6.15, 5.0, 6.6, 1.75, fill=RGBColor(0xFF, 0xF3, 0xEA))
text(s, 6.4, 5.15, 6.1, 0.4, "Limitation", 15, HEAT, bold=True)
text(s, 6.4, 5.55, 6.1, 1.2, "Trained on synthetic Gazebo images only: on real photos it generalises poorly "
     "compared with the stock YOLO. A real drone would need real (or mixed) training data.", 13, INK)
footer(s, n)
notes(s, "Our teammate trained the model on images we collected in the simulator; labels came automatically from "
         "the person's known position, so no hand labelling was needed. Validation results are near perfect because "
         "the data is synthetic and consistent; mAP50-95 of 80 % shows the boxes are tight but not perfect. Be honest "
         "about the limitation: it does not transfer well to real photos.")

# ================================================================== 11 · YOLO in the mission
s = new()
title(s, "YOLO in the mission: how a find is confirmed", "7 · YOLO")
flow = [("RGB photo", "down or front camera\n1280 × 960"), ("YOLOv8n", "ONNX, onnxruntime\n≈ 0.1 s on CPU"),
        ("Box + confidence", "drawn on the saved\nphoto (*_yolo.png)"), ("Decision", "with drone 3's\nthermal sighting")]
for i, (h_, d) in enumerate(flow):
    x = 0.6 + i * 3.1
    box(s, x, 1.85, 2.6, 1.3, fill=PURPLE if i != 1 else OK)
    text(s, x, 1.97, 2.6, 0.4, h_, 16, WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(s, x, 2.4, 2.6, 0.7, d, 12, WHITE, align=PP_ALIGN.CENTER)
    if i < 3:
        arrow(s, x + 2.62, 2.5, x + 3.08, 2.5, color=PURPLE)
rules = [("Thermal sighting", "YOLO person in a photo", "CONFIRMED", OK),
         ("Thermal sighting", "no person in either photo", "THERMAL ONLY", RGBColor(0x4C, 0x7B, 0xD9)),
         ("Nothing during the hover", "—", "NOT FOUND", RGBColor(0xD9, 0x3B, 0x4F))]
text(s, 0.6, 3.5, 6.0, 0.4, "Decision rule", 17, DARK, bold=True)
for i, (a, b, res, col) in enumerate(rules):
    y = 4.0 + i * 0.85
    box(s, 0.6, y, 2.3, 0.7, fill=SKY)
    text(s, 0.7, y + 0.2, 2.1, 0.4, a, 12.5, INK, align=PP_ALIGN.CENTER)
    text(s, 2.95, y + 0.17, 0.3, 0.4, "+", 18, MUTED, bold=True, align=PP_ALIGN.CENTER)
    box(s, 3.3, y, 2.4, 0.7, fill=SKY)
    text(s, 3.4, y + 0.2, 2.2, 0.4, b, 12.5, INK, align=PP_ALIGN.CENTER)
    text(s, 5.75, y + 0.17, 0.35, 0.4, "→", 18, MUTED, bold=True, align=PP_ALIGN.CENTER)
    box(s, 6.15, y, 1.9, 0.7, fill=col)
    text(s, 6.15, y + 0.2, 1.9, 0.4, res, 13, WHITE, bold=True, align=PP_ALIGN.CENTER)
picture(s, ["face_yolo_full.png", "face_yolo.png"], 8.45, 3.5, 4.3, 3.22, frame=OK)
caption(s, 8.45, 6.75, 4.3, f"Face-to-face photo as saved by the coordinator: person {YC['face']:.2f}", OK, 11.5,
        PP_ALIGN.CENTER)
footer(s, n)
notes(s, "Both RGB photos go through the model inside the coordinator. A target is confirmed only when two "
         "independent sensors agree: the thermal camera saw body heat and YOLO found a person. Thermal alone is "
         "reported as thermal_only so rescuers know it may be a warm rock or an animal. Without the model the system "
         "falls back to thermal-only confirmation, as before.")

# ================================================================== 12 · mission walk-through
s = new()
title(s, "Mission from start to finish", "8 · Demonstration")
steps = [("Launch", "One command starts everything; both search drones take off together"),
         ("Search", "Terrain-following thermal sweeps of the west and east halves"),
         ("Failure", "A search drone fails; PX4 failsafe lands it"),
         ("Takeover", "Drone 2 resumes from the failed drone's last waypoint"),
         ("Detect", "Body heat found; GPS within about 2 m"),
         ("Confirm", "Drone 3: thermal + 2 RGB photos + YOLO; all drones land")]
for i, (h_, d) in enumerate(steps):
    x = 0.6 + i * 2.07
    badge(s, x + 0.62, 1.95, 0.7, str(i + 1), HEAT if i in (2, 4) else PURPLE, 18)
    if i < len(steps) - 1:
        ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x + 1.42), Inches(2.3), Inches(x + 2.6), Inches(2.3))
        ln.line.color.rgb = LINE
        ln.line.width = Pt(2)
    text(s, x, 2.85, 1.95, 0.4, h_, 16, DARK, bold=True, align=PP_ALIGN.CENTER)
    text(s, x, 3.3, 1.95, 1.3, d, 13, INK, align=PP_ALIGN.CENTER)
box(s, 0.6, 4.85, 12.15, 1.85, fill=RGBColor(0xEE, 0xE9, 0xFB))
text(s, 0.95, 5.05, 11.5, 0.4, "What counts as success", 18, DARK, bold=True)
bullets(s, 0.95, 5.5, 11.5, 1.2, [
    "The person is detected by a search drone and confirmed by drone 3 (thermal + YOLO) within a few metres of the "
    "true position.",
    "The search continues despite a drone failure, and every drone except the failed one lands back on its pad.",
], 15, gap=4)
footer(s, n)
notes(s, "Run the mission live: ~/sar_sim/run_mission.sh --battery-fail and open the dashboard. Narrate the six "
         "steps as they happen.")

# ================================================================== 13 · results
s = new()
title(s, "Results", "8 · Demonstration")
stats = [("≈ 1 m", "position error of the\nconfirmed person"), ("1 s", "from detection to\nconfirmation launch"),
         ("6 ms", "from failsafe to\nbackup takeover"), (f"{YC['face']:.2f}", "YOLO confidence on the\nface-to-face photo")]
for i, (big, small) in enumerate(stats):
    x = 0.6 + i * 3.08
    box(s, x, 1.8, 2.85, 2.0, fill=SKY)
    text(s, x, 2.0, 2.85, 0.9, big, 40, PURPLE, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + 0.2, 2.95, 2.45, 0.8, small, 13, INK, align=PP_ALIGN.CENTER)
picture(s, MAP, 0.6, 4.1, h=2.75)
bullets(s, 5.6, 4.15, 7.2, 2.7, [
    "Detection errors of 0.5–2.4 m across runs; confirmed by drone 3's own thermal camera.",
    f"YOLO found the person in both RGB photos: {YC['above']:.2f} from above, {YC['face']:.2f} face to face.",
    "The backup finished the failed drone's lines and the person was still found in every failure run.",
    "Recalled drones landed within 10 cm of their takeoff point.",
], 14, gap=6)
footer(s, n)
notes(s, "Numbers from our logged runs. The map is the replay of the demo run: both search drones sweep, drone 0 "
         "detects the person (star), drone 3 confirms with thermal + YOLO and every drone lands on its pad. In the "
         "failure runs the backup took over the failed drone's lines and the person was still found.")

# ================================================================== 14 · dashboard
s = new()
title(s, "Live monitoring dashboard", "Live sensor feedback")
picture(s, DASH, 0.6, 1.75, w=8.2)
bullets(s, 9.2, 1.85, 3.6, 5.0, [
    ("Map:", "every drone's position, heading and path."),
    ("Coordinates:", "east/north, GPS, altitude, speed, 5 × per second."),
    ("Confirmation photos:", "thermal, from above and face to face, each with its YOLO result."),
    ("Key moments:", "shown one at a time, at least 8 s each, so nothing flashes past."),
    ("Events:", "failures, takeovers, recall, confirmation."),
], 14, gap=8)
footer(s, n)
notes(s, "The dashboard reads Gazebo's pose stream and the coordinator's ROS 2 topics. The confirmation panel keeps "
         "the three photos of each person on screen; our demo video is a recording of this page.")

# ================================================================== 15 · challenges
s = new()
title(s, "Challenges and how we solved them", "9 · Challenges")
ch = [("False alarm from a failing drone", "During an emergency landing a tilted drone reported heat 15–45 m from the person.",
       "Ignore detections from failed drones."),
      ("PX4 skipped the mission", "An identical plan was treated as already finished, so drones never took off.",
       "Start the mission explicitly from item 0 after arming."),
      ("Settings survived restarts", "Battery-failure parameters stayed saved, so the next run failed at takeoff.",
       "Reset PX4 to defaults at the start and end of each run."),
      ("Slow simulation in a VM", "12 cameras rendered on the CPU ran at 0.03–0.37 × real time.",
       "Headless Gazebo; cameras render only when needed."),
      ("Pointing the face-to-face camera", "The drone does not know which way the person faces, and the ground slopes.",
       "Pick the side closest to eye level; shoot only when in place and facing them."),
      ("Sensor timeouts under load", "When the VM stalls, PX4 sees an accelerometer timeout and lands the drone.",
       "Treated as a drone failure: the backup takes over automatically.")]
for i, (h_, prob, fix) in enumerate(ch):
    x = 0.6 + (i % 3) * 4.1
    y = 1.8 + (i // 3) * 2.55
    box(s, x, y, 3.85, 2.35, fill=SKY)
    text(s, x + 0.25, y + 0.18, 3.4, 0.7, h_, 15.5, DARK, bold=True)
    text(s, x + 0.25, y + 0.85, 3.4, 0.8, prob, 12, INK)
    text(s, x + 0.25, y + 1.62, 3.4, 0.7, [[("Fix: ", {"bold": True, "color": PURPLE}), (fix, {})]], 12, INK)
footer(s, n)
notes(s, "Pick one challenge to explain in detail. The false alarm is the best story: a real bug found in a test "
         "run, why it happened (a tilted camera projects the heat to the wrong ground point), and the fix.")

# ================================================================== 16 · limitations and next steps
s = new()
title(s, "Limitations and next steps", "9 · Challenges")
box(s, 0.6, 1.8, 5.9, 4.95, fill=SKY)
text(s, 0.95, 2.05, 5.3, 0.45, "Limitations", 21, DARK, bold=True)
bullets(s, 0.95, 2.7, 5.3, 4.0, [
    "The YOLO model is trained on simulator images only and does not generalise well to real photos.",
    "The drone does not know which way the person faces, so the face photo can show their side.",
    "Simulation speed in a VM limits the search area and can trigger sensor-timeout failsafes.",
    "No active collision avoidance; drones are kept apart by height layers.",
], 15, mark=HEAT)
text(s, 6.95, 1.8, 5.8, 0.45, "Next steps", 21, DARK, bold=True)
bullets(s, 6.95, 2.45, 5.8, 4.3, [
    "Retrain YOLO on mixed real + simulated images for real-world use.",
    "Detect the person's orientation to always photograph the face.",
    "Live alerts with the photos in QGroundControl for the rescue team.",
    "Active collision avoidance at the shared launch site.",
    "Real hardware trial with a thermal camera.",
], 15, gap=10)
footer(s, n)
notes(s, "Be honest about what the prototype does not do yet and how we would get it closer to a real rescue tool.")

# ================================================================== 17 · documentation, team, QR
s = new(dark=True)
title(s, "Run it yourself", "Documentation", dark=True)
box(s, 0.6, 1.85, 6.3, 2.35, fill=RGBColor(0x30, 0x1D, 0x7A))
text(s, 0.9, 2.05, 5.8, 2.0, ["~/sar_sim/install.sh", "~/sar_sim/yolo_model/export_onnx.sh",
                             "~/sar_sim/run_mission.sh --battery-fail", "firefox http://localhost:8080",
                             "~/sar_sim/stop_all.sh"], 15, TEAL, font="Courier New")
bullets(s, 0.6, 4.45, 6.3, 2.4, [
    "README: dependencies, step-by-step setup, launch, control, monitoring, troubleshooting.",
    "Code: mission scripts, ROS 2 nodes, YOLO model, models, world, launch and configuration files.",
    "Demo video: recording of the live dashboard during the mission.",
], 14, SOFT, gap=6, mark=TEAL)
box(s, 7.4, 1.85, 5.35, 2.35, fill=PURPLE)
text(s, 7.7, 2.0, 4.8, 0.4, "Team", 14, TEAL, bold=True)
text(s, 7.7, 2.4, 4.8, 1.2, bp.TEAM_MEMBERS, 16, WHITE, bold=True)
text(s, 7.7, 3.62, 4.8, 0.4, [[("Instructor  ", {"color": TEAL, "size": 12}), (bp.INSTRUCTOR, {"bold": True})]], 15,
     WHITE)
for i, (nm, lab) in enumerate([("qr_video.png", "Demo video"), ("qr_repo.png", "GitHub repo")]):
    x = 7.75 + i * 2.6
    box(s, x - 0.1, 4.45, 2.1, 2.4, fill=WHITE)
    picture(s, nm, x, 4.55, w=1.9, frame=False)
    text(s, x - 0.1, 6.45, 2.1, 0.35, lab, 13, DARK, bold=True, align=PP_ALIGN.CENTER)
footer(s, n, dark=True)
notes(s, "Close with how to run it (one command after setup), where the code and video are, and thank the "
         "audience. Take questions.")

prs.save(OUT)
print(f"saved {OUT} ({n} slides)")
r = subprocess.run(["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", HERE, OUT],
                   capture_output=True, text=True, timeout=240)
print(r.stdout.strip() or r.stderr.strip())
