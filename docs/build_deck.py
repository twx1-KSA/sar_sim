#!/usr/bin/env python3
"""Build the SAR project presentation (16:9, python-pptx). Images come from IMG (see bottom)."""
import os
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

IMG = sys.argv[1]
OUT = sys.argv[2]

NAVY = RGBColor(0x0F, 0x1B, 0x2D)      # dominant dark
INK = RGBColor(0x1F, 0x29, 0x37)       # body text on light
MUTED = RGBColor(0x5B, 0x67, 0x78)
EMBER = RGBColor(0xFF, 0x6B, 0x35)     # heat / detection accent
TEAL = RGBColor(0x2A, 0x9D, 0x8F)      # drones / systems
SKY = RGBColor(0xE8, 0xF1, 0xF2)       # light card tint
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = 13.333, 7.5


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
            r.font.italic = o.get("italic", False)
            r.font.name = o.get("font", font)
            r.font.color.rgb = o.get("color", color)
        p.space_after = Pt(o.get("after", 6) if segs else 6)
    return tb


def bullets(slide, x, y, w, h, items, size=16, color=INK, gap=8):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        head, rest = it if isinstance(it, tuple) else (None, it)
        r0 = p.add_run()
        r0.text = "▸  "
        r0.font.size, r0.font.color.rgb, r0.font.name = Pt(size), EMBER, BODY
        if head:
            r = p.add_run()
            r.text = head + " "
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), True, color, BODY
        r = p.add_run()
        r.text = rest
        r.font.size, r.font.color.rgb, r.font.name = Pt(size), color, BODY
        p.space_after = Pt(gap)
    return tb


def box(slide, x, y, w, h, fill=SKY, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1.25)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.shadow.inherit = False
    return s


def circle_badge(slide, x, y, d, label, fill=TEAL, size=16):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), True, WHITE, BODY
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c


def picture(slide, name, x, y, w=None, h=None, frame=True):
    path = os.path.join(IMG, name)
    if not os.path.exists(path):
        box(slide, x, y, w or 4, h or 3, fill=SKY)
        text(slide, x, y + (h or 3) / 2 - 0.2, w or 4, 0.4, f"[{name} missing]", 12, MUTED, align=PP_ALIGN.CENTER)
        return None
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    pic = slide.shapes.add_picture(path, Inches(x), Inches(y), **kw)
    if frame:
        pic.line.color.rgb = RGBColor(0xC9, 0xD3, 0xDC)
        pic.line.width = Pt(1)
    return pic


def title(slide, t, kicker=None, dark=False):
    if kicker:
        text(slide, 0.6, 0.38, 9, 0.35, kicker.upper(), 12, EMBER, bold=True)
    text(slide, 0.6, 0.68, 12.1, 0.9, t, 34, WHITE if dark else NAVY, bold=True, font=HEAD, name="Title")


def footer(slide, n, dark=False):
    text(slide, 0.6, 7.02, 8, 0.3, "Autonomous Multi-UAV Search and Rescue  ·  PX4 SITL · Gazebo Harmonic · ROS 2 Humble",
         10, RGBColor(0x9A, 0xA6, 0xB2) if dark else MUTED)
    text(slide, 12.2, 7.02, 0.6, 0.3, str(n), 10, RGBColor(0x9A, 0xA6, 0xB2) if dark else MUTED, align=PP_ALIGN.RIGHT)


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


n = 0


def new(dark=False):
    global n
    n += 1
    s = prs.slides.add_slide(BLANK)
    bg(s, NAVY if dark else WHITE)
    return s


# 1 ─ Title ───────────────────────────────────────────────────────────────────────────────────
s = new(dark=True)
picture(s, "map_final.png", 7.0, 0.0, h=7.5, frame=False)
shade = box(s, 6.95, 0, 0.6, 7.5, fill=NAVY, shape=MSO_SHAPE.RECTANGLE)
text(s, 0.7, 1.2, 6.0, 0.4, "UAV PROJECT  ·  AUTONOMOUS MISSION IN SIMULATION", 13, EMBER, bold=True)
text(s, 0.7, 1.7, 6.0, 2.6, "Autonomous Multi-UAV Search and Rescue", 40, WHITE, bold=True, font=HEAD)
text(s, 0.7, 4.55, 6.0, 1.2, "Four drones find a missing person in the mountains by body heat, confirm the find "
     "with a close-up, and replace a drone whose battery fails, with no pilot.", 17, RGBColor(0xC9, 0xD6, 0xE3))
text(s, 0.7, 6.0, 6.0, 0.4, "PX4 SITL  ·  Gazebo Harmonic  ·  ROS 2 Humble  ·  Python", 14, TEAL, bold=True)
notes(s, "Introduce the project in one sentence: a fully autonomous team of four simulated drones that searches "
         "a mountain area, detects a missing person by body heat, confirms the find, and copes with a drone failure. "
         "The picture is the real top-down replay of one of our runs.")

# 2 ─ Problem and idea (Project idea, 15) ─────────────────────────────────────────────────────
s = new()
title(s, "The problem and our idea", "1 · Project idea")
box(s, 0.6, 1.75, 5.9, 4.95, fill=SKY)
text(s, 0.95, 2.0, 5.3, 0.45, "The problem", 20, NAVY, bold=True, font=HEAD)
bullets(s, 0.95, 2.6, 5.3, 4.0, [
    ("Time is critical.", "A missing hiker's survival odds fall fast; mountain searches on foot take hours."),
    ("Hard terrain.", "Steep slopes and ridges make low, safe flying and line-of-sight difficult."),
    ("One drone is fragile.", "A single drone with a pilot covers little ground and stops when its battery runs out."),
], 15)
text(s, 6.95, 1.75, 5.8, 0.45, "Our idea: a drone team with roles", 20, NAVY, bold=True, font=HEAD)
roles = [("0", "Search west", "Thermal sweeps, terrain-following", TEAL),
         ("1", "Search east", "Thermal sweeps, terrain-following", TEAL),
         ("2", "Backup", "Takes over a failed drone's area", RGBColor(0x4C, 0x9B, 0x6E)),
         ("3", "Confirmation", "Flies to each find, RGB close-up", EMBER)]
for i, (d, r, desc, c) in enumerate(roles):
    yy = 2.4 + i * 1.08
    circle_badge(s, 6.95, yy, 0.7, d, c, 18)
    text(s, 7.85, yy + 0.02, 4.9, 0.35, r, 16, INK, bold=True)
    text(s, 7.85, yy + 0.38, 4.9, 0.35, desc, 14, MUTED)
footer(s, n)
notes(s, "Explain the problem: finding a missing person in mountains is slow and dangerous. Our idea is a team of "
         "four drones with fixed roles. Two search in parallel, one stands by as a backup, one confirms every find "
         "so a false alarm never sends rescuers to the wrong place.")

# 3 ─ How it differs ─────────────────────────────────────────────────────────────────────────
s = new()
title(s, "How it differs from similar solutions", "1 · Project idea")
cols = [("Typical drone search", ["One drone, manual pilot or fixed grid", "Operator watches the video to spot people",
                                   "Flat-altitude flight plan", "Mission ends if the drone fails"], MUTED, SKY),
        ("Our system", ["Four drones, fully autonomous from takeoff to landing", "Thermal detector reports the person's GPS position",
                        "Terrain-following at 20 m above ground on a mountain", "Backup drone resumes from the failed drone's last waypoint",
                        "Dedicated drone confirms each find with an RGB close-up", "Search stops and all drones fly home once the person is found"],
         NAVY, RGBColor(0xFF, 0xF1, 0xEB))]
for i, (h_, items, hc, fill) in enumerate(cols):
    x = 0.6 + i * 6.2
    box(s, x, 1.75, 5.9, 4.95, fill=fill)
    text(s, x + 0.35, 2.0, 5.2, 0.45, h_, 20, hc, bold=True, font=HEAD)
    bullets(s, x + 0.35, 2.65, 5.25, 4.0, items, 15)
footer(s, n)
notes(s, "Compare with the usual approach: one drone, a human watching a video feed, a flat flight plan. Ours is "
         "autonomous end to end, follows the terrain, locates the person in GPS coordinates automatically, confirms "
         "each find and survives a drone failure.")

# 4 ─ Drone and world (10) ─────────────────────────────────────────────────────────────────────
s = new()
title(s, "Drone model and world", "2 · Drone and world model")
picture(s, "front_view.png", 0.6, 1.75, w=5.8)
text(s, 0.6, 6.25, 5.8, 0.6, "Front camera of a search drone over the mountain; the four launch pads are in the valley.",
     12, MUTED)
bullets(s, 6.9, 1.8, 5.9, 5.0, [
    ("Drone:", "PX4 X500 quadcopter (x500_dual_cam) with three cameras, flown by PX4 SITL; 4 instances, one per role."),
    ("World:", "500 × 500 m heightmap mountain, 90 m of relief, real GPS origin (Riyadh, 600 m AMSL)."),
    ("Launch site:", "four 3 × 3 m pads 8 m apart in the centre, each levelled on the slope so every drone spawns flat."),
    ("Missing person:", "Rescue Randy model with a 37 °C thermal signature, hidden 99 m from the launch site."),
    ("Spawning:", "start_drones.sh starts Gazebo and 4 PX4 SITL instances; all report level and ready."),
], 15)
footer(s, n)
notes(s, "Show the drone and world live in Gazebo if possible. Points: modified X500 with three sensors, heightmap "
         "terrain with real GPS reference, four levelled pads (the slope tipped drones over before), and a person "
         "model that is warm in the thermal camera.")

# 5 ─ Sensors and ROS 2 (10) ───────────────────────────────────────────────────────────────────
s = new()
title(s, "Onboard sensors and live ROS 2 data", "2 · ROS 2 sensor node")
rows = [("Thermal camera", "320 × 240 · 0.01 K", "Finds body heat; detector node computes the person's GPS", EMBER),
        ("Down RGB camera", "1280 × 960 · down", "Close-up photo that confirms the person", TEAL),
        ("Front RGB camera", "1280 × 960 · front", "Situational view for the operator", MUTED)]
for i, (nm, spec, role, c) in enumerate(rows):
    yy = 1.8 + i * 1.05
    box(s, 0.6, yy, 6.3, 0.9, fill=SKY)
    circle_badge(s, 0.8, yy + 0.17, 0.56, str(i + 1), c, 14)
    text(s, 1.55, yy + 0.1, 5.2, 0.35, [[(nm, {"bold": True}), ("   " + spec, {"color": MUTED, "size": 13})]], 15)
    text(s, 1.55, yy + 0.47, 5.2, 0.35, role, 13, INK)
text(s, 0.6, 5.05, 6.3, 0.35, "Data path", 16, NAVY, bold=True, font=HEAD)
text(s, 0.6, 5.45, 6.3, 1.4, "Gazebo sensor  →  ros_gz_bridge  →  /droneN/thermal_camera/image_raw  →  thermal_detector "
     "(ROS 2 node, one per drone)  →  /sar/detections (JSON: GPS, temperature, image)", 13, INK)
picture(s, "thermal_zoom.png", 7.3, 1.8, w=2.6)
picture(s, "closeup_zoom.png", 10.15, 1.8, w=2.6)
text(s, 7.3, 3.85, 2.6, 0.5, "Thermal detection (live, zoomed): box and temperature", 11, MUTED)
text(s, 10.15, 3.85, 2.6, 0.5, "RGB close-up from the confirmation drone", 11, MUTED)
picture(s, "cameras_grid.png", 8.6, 4.45, h=2.35)
text(s, 7.3, 4.5, 1.2, 2.2, "All 4 drones × 4 camera feeds at one moment", 11, MUTED)
footer(s, n)
notes(s, "Explain each sensor's role. Then show live ROS 2 data: ros2 topic list | grep drone0, "
         "ros2 topic hz /drone0/thermal_camera/image_raw (about 25 Hz), ros2 topic echo /sar/detections, and the "
         "dashboard's key-moments panel. The grid shows all four drones' cameras at one instant.")

# 6 ─ Architecture / integration (10) ──────────────────────────────────────────────────────────
s = new()
title(s, "System integration", "System integration")
def node(x, y, w, h, t1, t2, fill, tc=WHITE):
    b = box(s, x, y, w, h, fill=fill)
    text(s, x + 0.15, y + 0.12, w - 0.3, 0.4, t1, 15, tc, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + 0.15, y + 0.5, w - 0.3, h - 0.55, t2, 12, tc, align=PP_ALIGN.CENTER)
    return b
def arrow(x1, y1, x2, y2, label=None, lx=None, ly=None):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = MUTED
    c.line.width = Pt(1.75)
    ln = c.line._get_or_add_ln()
    from pptx.oxml.ns import qn
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    if label:
        text(s, lx, ly, 2.6, 0.3, label, 11, MUTED, align=PP_ALIGN.CENTER)
node(0.6, 1.9, 3.0, 1.25, "Gazebo Harmonic", "world, physics, 12 cameras", NAVY)
node(5.15, 1.9, 3.0, 1.25, "PX4 SITL × 4", "flight control, failsafes", NAVY)
node(9.75, 1.9, 3.0, 1.25, "Mission scripts", "sar_mission.py × 2 (pymavlink)", TEAL)
node(0.6, 4.3, 3.0, 1.25, "ros_gz_bridge", "camera topics into ROS 2", TEAL)
node(5.15, 4.3, 3.0, 1.25, "thermal_detector × 4", "ROS 2 nodes → /sar/detections", EMBER)
node(9.75, 4.3, 3.0, 1.25, "sar_coordinator", "ROS 2 node: targets, backup, recall", EMBER)
node(5.15, 5.95, 3.0, 0.85, "Live dashboard", "web page, port 8080", RGBColor(0x37, 0x41, 0x51))
arrow(3.6, 2.52, 5.15, 2.52, "motors ⇄ sensors", 3.1, 2.12)
arrow(9.75, 2.52, 8.15, 2.52, "MAVLink missions", 7.65, 2.12)
arrow(2.1, 3.15, 2.1, 4.3, "images", 2.2, 3.55)
arrow(3.6, 4.92, 5.15, 4.92)
arrow(8.15, 4.92, 9.75, 4.92, "detections", 7.65, 4.52)
arrow(11.25, 4.3, 7.4, 3.15, "MAVLink: sorties, takeover, recall", 9.6, 3.45)
arrow(9.75, 5.3, 8.15, 6.2)
footer(s, n)
notes(s, "Walk the arrows: Gazebo simulates the world and the sensors; PX4 SITL flies each drone; our mission "
         "scripts and the coordinator command PX4 over MAVLink; camera images reach ROS 2 through ros_gz_bridge; "
         "the detectors publish detections; the coordinator turns them into actions; the dashboard shows it all.")

# 7 ─ Autonomous control (15) ──────────────────────────────────────────────────────────────────
s = new()
title(s, "Autonomous control", "3 · Autonomous control")
picture(s, "plan.png", 0.6, 1.75, h=4.95)
bullets(s, 6.0, 1.8, 6.8, 5.0, [
    ("Search plan:", "north–south sweep lines 36 m apart (thermal swath ≈ 47 m at 20 m above ground); every "
                     "waypoint at terrain height + 20 m, climbs and descents limited to 80 % of PX4's limits."),
    ("Mission:", "sar_mission.py uploads the plan to PX4, arms, starts from item 0, flies at 10 m/s and lands on the pad."),
    ("Confirmation:", "about 1 s after a detection the coordinator launches drone 3: transit at 35 m, descend to 10 m, "
                      "hover, close-up; new finds join its trip in the air."),
    ("Backup:", "a failsafe, lost link or early disarm hands the remaining waypoints to drone 2 (transit 28 m)."),
    ("Stop when found:", "the search drones get a terrain-following route home and land."),
], 14, gap=7)
footer(s, n)
notes(s, "The picture is drone 0's real planned route over the terrain. Explain the control chain: plan, upload, "
         "arm, mission, land, and the three behaviours the coordinator adds: confirmation, backup takeover, recall. "
         "Mention the separation by height: search 20 m, backup 28 m, confirmation 35 m.")

# 8 ─ Mission walk-through + success (Demonstration, 30) ──────────────────────────────────────
s = new()
title(s, "Mission from start to finish", "4 · Demonstration")
steps = [("Launch", "One command starts everything; both search drones take off together"),
         ("Search", "Terrain-following thermal sweeps of the west and east halves"),
         ("Failure", "Drone 0's battery drains; PX4 failsafe lands it"),
         ("Takeover", "Drone 2 resumes from drone 0's last waypoint"),
         ("Detect", "Body heat found; GPS within about 2 m"),
         ("Confirm", "Drone 3 descends, sees the person, RGB close-up; all land")]
for i, (h_, d) in enumerate(steps):
    x = 0.6 + i * 2.07
    circle_badge(s, x + 0.62, 1.95, 0.7, str(i + 1), EMBER if i in (2, 4) else TEAL, 18)
    if i < len(steps) - 1:
        ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x + 1.42), Inches(2.3), Inches(x + 2.6), Inches(2.3))
        ln.line.color.rgb = RGBColor(0xC9, 0xD3, 0xDC)
        ln.line.width = Pt(2)
    text(s, x, 2.85, 1.95, 0.4, h_, 16, NAVY, bold=True, align=PP_ALIGN.CENTER)
    text(s, x, 3.3, 1.95, 1.3, d, 13, INK, align=PP_ALIGN.CENTER)
box(s, 0.6, 4.85, 12.15, 1.85, fill=RGBColor(0xFF, 0xF1, 0xEB))
text(s, 0.95, 5.05, 11.5, 0.4, "What counts as success", 18, NAVY, bold=True, font=HEAD)
bullets(s, 0.95, 5.5, 11.5, 1.2, [
    "The person is detected by a search drone and confirmed by drone 3 within a few metres of the true position.",
    "The search continues despite the battery failure, and every drone except the failed one lands back on its pad.",
], 15, gap=4)
footer(s, n)
notes(s, "Run the mission live: ~/sar_sim/run_mission.sh --battery-fail and open the dashboard. Narrate the six "
         "steps as they happen. Success criteria: detection and confirmation within a few metres, the search "
         "survives the failure, and all healthy drones land on their pads.")

# 9 ─ Results ─────────────────────────────────────────────────────────────────────────────────
s = new()
title(s, "Results", "4 · Demonstration")
stats = [("≈ 1 m", "position error of the\nconfirmed person"), ("1 s", "from detection to\nconfirmation launch"),
         ("6 ms", "from battery failsafe to\nbackup takeover"), ("5 min", "flying time for the\n120 m search area")]
for i, (big, small) in enumerate(stats):
    x = 0.6 + i * 3.08
    box(s, x, 1.8, 2.85, 2.0, fill=SKY)
    text(s, x, 2.0, 2.85, 0.9, big, 40, EMBER, bold=True, font=HEAD, align=PP_ALIGN.CENTER)
    text(s, x + 0.2, 2.95, 2.45, 0.8, small, 13, INK, align=PP_ALIGN.CENTER)
picture(s, "map_final.png", 0.6, 4.1, h=2.75)
bullets(s, 5.6, 4.15, 7.2, 2.7, [
    "Detection errors of 0.5–2.4 m across runs; confirmed by drone 3's own thermal camera.",
    "The backup found the person on the failed drone's remaining lines in every battery-failure run.",
    "Recalled drones landed within 10 cm of their takeoff point.",
], 14, gap=6)
footer(s, n)
notes(s, "Numbers from our logged runs: detection error, reaction times, flying time. The map is the replay of "
         "the battery-failure run: drone 0 stops, drone 2 continues its lines, the star marks the confirmed person.")

# 10 ─ Dashboard ──────────────────────────────────────────────────────────────────────────────
s = new()
title(s, "Live monitoring dashboard", "Live sensor feedback")
picture(s, "dashboard.png", 0.6, 1.7, w=8.2)
bullets(s, 9.2, 1.8, 3.6, 5.0, [
    ("Map:", "every drone's position, heading and path."),
    ("Coordinates:", "east/north, GPS, altitude, speed, 5 × per second."),
    ("Key moments:", "the thermal detection and the RGB close-up appear the moment they are taken."),
    ("Events:", "failures, takeovers, recall, confirmation."),
], 14, gap=8)
footer(s, n)
notes(s, "This is the dashboard during the demo run. It reads Gazebo's pose stream and the coordinator's ROS 2 "
         "topics. The key-moments panel shows the thermal image when a search drone detects body heat and the "
         "RGB close-up when drone 3 confirms. Our demo video is a recording of this page.")

# 11 ─ Challenges ─────────────────────────────────────────────────────────────────────────────
s = new()
title(s, "Challenges and how we solved them", "4 · Demonstration")
ch = [("False alarm from a failing drone", "During its emergency landing, drone 0 (tilted, braking) reported heat 15–45 m from the person and stopped the search.",
       "The coordinator now ignores detections from failed drones."),
      ("PX4 skipped the mission", "PX4 SITL keeps the last mission; an identical plan was treated as already finished, so drones never took off.",
       "Start the mission explicitly from item 0 after arming."),
      ("Settings survived restarts", "PX4 saved the battery-failure parameters, so the next run failed at takeoff.",
       "Reset to PX4 defaults and save to disk at start and end of the scenario."),
      ("Slow simulation in a VM", "12 cameras rendered on the CPU ran at 0.03–0.37 × real time.",
       "Headless Gazebo, cameras only render when needed, a 120 m search area.")]
for i, (h_, prob, fix) in enumerate(ch):
    x = 0.6 + (i % 2) * 6.2
    y = 1.75 + (i // 2) * 2.55
    box(s, x, y, 5.9, 2.3, fill=SKY)
    text(s, x + 0.3, y + 0.2, 5.3, 0.4, h_, 17, NAVY, bold=True, font=HEAD)
    text(s, x + 0.3, y + 0.68, 5.3, 0.9, prob, 13, INK)
    text(s, x + 0.3, y + 1.62, 5.3, 0.6, [[("Fix: ", {"bold": True, "color": TEAL}), (fix, {})]], 13, INK)
footer(s, n)
notes(s, "Pick one challenge to explain in detail, the false alarm is the best story: a real bug we found in a "
         "test run, why it happened (a tilted camera projects the heat to the wrong ground point), and the fix.")

# 12 ─ Documentation and conclusion ──────────────────────────────────────────────────────────
s = new(dark=True)
title(s, "Run it yourself", "Documentation", dark=True)
code = box(s, 0.6, 1.8, 6.3, 2.3, fill=RGBColor(0x17, 0x25, 0x3A))
text(s, 0.9, 2.0, 5.8, 2.0, ["~/sar_sim/install.sh", "~/sar_sim/run_mission.sh --battery-fail",
                             "firefox http://localhost:8080", "~/sar_sim/stop_all.sh"],
     15, RGBColor(0xC9, 0xF2, 0xE9), font="Courier New")
bullets(s, 0.6, 4.4, 6.3, 2.4, [
    "README: dependencies, step-by-step setup, launch, control, monitoring, troubleshooting.",
    "Code: mission scripts, ROS 2 nodes, models, world, launch and configuration files.",
    "Demo video: recording of the live dashboard during the mission.",
], 14, RGBColor(0xDB, 0xE4, 0xEC), gap=6)
text(s, 7.5, 1.8, 5.3, 0.45, "Next steps", 20, EMBER, bold=True, font=HEAD)
bullets(s, 7.5, 2.4, 5.3, 4.3, [
    "RGB person classifier to reject warm rocks and animals.",
    "Active collision avoidance at the shared launch site.",
    "Live alerts in QGroundControl for the rescue team.",
    "Real hardware trial with a thermal camera.",
], 15, RGBColor(0xDB, 0xE4, 0xEC), gap=8)
footer(s, n, dark=True)
notes(s, "Close with how to run it (one command), what we submit, and what we would do next. Thank the audience "
         "and take questions.")

prs.save(OUT)
print(f"saved {OUT} ({n} slides)")
