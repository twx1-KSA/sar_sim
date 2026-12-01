#!/usr/bin/env python3
"""One-page A4 poster for the SAR project, styled after the Tuwaiq UAV project brief.

    python3 ~/sar_sim/docs/build_poster.py            # -> ~/sar_sim/docs/SAR_poster.pdf (+ .png preview)

Edit TEAM, PHOTOS and the text constants below, then run it again.
"""

import os
import subprocess

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

HERE = os.path.dirname(os.path.abspath(__file__))
SAR = os.path.dirname(HERE)
OUT = os.path.join(HERE, "SAR_poster.pdf")

# ---------------------------------------------------------------- content to fill in
TEAM_MEMBERS = ["Faris Alsefri", "Ali Alqahtani", "Maher Alshammari"]
INSTRUCTOR = "Yazan Hussain"
TEAM = "Team: " + ", ".join(TEAM_MEMBERS) + "  ·  Instructor: " + INSTRUCTOR
REPO_URL = "https://github.com/twx1-KSA/sar_sim"
# YOLO confidence on the poster's RGB photos (from the coordinator log of the run they come from)
YOLO_CONF = {"above": 0.88, "face": 0.93}
VIDEO_URL = "https://github.com/twx1-KSA/sar_sim/releases/tag/v1.0"   # release with the demo video
LOGO = os.environ.get("POSTER_LOGO", os.path.join(HERE, "poster_images", "tuwaiq_logo.png"))
IMG = os.path.join(HERE, "deck_images")
PHOTOS = {
    "map": os.path.join(IMG, "map_final.png"),
    "thermal": os.path.join(IMG, "thermal_zoom.png"),
    "above": os.path.join(IMG, "closeup_zoom.png"),
    "face": os.environ.get("POSTER_FACE", os.path.join(IMG, "closeup_zoom.png")),
    "dashboard": os.path.join(IMG, "dashboard.png"),
}
for k in PHOTOS:   # newer photos from the latest run, if present
    p = os.path.join(HERE, "poster_images", f"{k}.png")
    if os.path.isfile(p):
        PHOTOS[k] = p

# ---------------------------------------------------------------- style (from the Tuwaiq brief)
PURPLE = HexColor("#4F28B5")
PURPLE_D = HexColor("#3A1C8C")
TEAL = HexColor("#66F0CF")
BG = HexColor("#F2F2F9")
CARD = white
INK = HexColor("#1E1B2E")
MUTED = HexColor("#5E5A73")
LINE = HexColor("#DCDAEA")
ROLE = [HexColor("#4C9BFF"), HexColor("#FF5D5D"), HexColor("#3CCF7A"), HexColor("#FFA53D")]

F = "/usr/share/fonts/truetype/ubuntu/"
pdfmetrics.registerFont(TTFont("R", F + "Ubuntu-R.ttf"))
pdfmetrics.registerFont(TTFont("M", F + "Ubuntu-M.ttf"))
pdfmetrics.registerFont(TTFont("B", F + "Ubuntu-B.ttf"))
pdfmetrics.registerFont(TTFont("Mono", F + "UbuntuMono-R.ttf"))
pdfmetrics.registerFont(TTFont("Sym", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
pdfmetrics.registerFontFamily("R", normal="R", bold="B", italic="R", boldItalic="B")
ARROW = "<font name='Sym'>\u2192</font>"

W, H = A4
M = 22                      # page margin
GAP = 8

body = ParagraphStyle("body", fontName="R", fontSize=7.4, leading=9.6, textColor=INK)
small = ParagraphStyle("small", parent=body, fontSize=6.6, leading=8.4, textColor=MUTED)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=8, bulletIndent=0, bulletFontName="B",
                        bulletColor=PURPLE, bulletFontSize=7)


def para(c, text, x, top, w, style=body):
    """Draw a wrapped paragraph with its top at `top`; returns the y below it."""
    p = Paragraph(text, style)
    _, h = p.wrap(w, 1000)
    p.drawOn(c, x, top - h)
    return top - h


def bullets(c, items, x, top, w, gap=2.5, style=bullet):
    for it in items:
        top = para(c, it, x, top, w, ParagraphStyle("b", parent=style, bulletText="\u2022")) - gap
    return top


def card(c, x, y, w, h, fill=CARD, radius=6, stroke=None):
    c.setFillColor(fill)
    if stroke:
        c.setStrokeColor(stroke)
        c.setLineWidth(0.6)
    c.roundRect(x, y, w, h, radius, fill=1, stroke=1 if stroke else 0)


def heading(c, text, x, top, size=12.5, color=PURPLE):
    c.setFillColor(color)
    c.setFont("B", size)
    c.drawString(x, top - size, text)
    return top - size - 6


def image(c, path, x, y, w, h, radius=4):
    """Draw an image cropped to fill (x, y, w, h) with rounded corners."""
    img = ImageReader(path)
    iw, ih = img.getSize()
    s = max(w / iw, h / ih)
    dw, dh = iw * s, ih * s
    c.saveState()
    p = c.beginPath()
    p.roundRect(x, y, w, h, radius)
    c.clipPath(p, stroke=0, fill=0)
    c.drawImage(img, x - (dw - w) / 2, y - (dh - h) / 2, dw, dh)
    c.restoreState()


def num_dot(c, x, y, n, color, r=6.5, txt=white, size=7.5):
    c.setFillColor(color)
    c.circle(x, y, r, stroke=0, fill=1)
    c.setFillColor(txt)
    c.setFont("B", size)
    c.drawCentredString(x, y - size * 0.35, str(n))


def qr_code(c, url, x, y, size):
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    w = QrCodeWidget(url, barLevel="M", barBorder=1)
    x0, y0, x1, y1 = w.getBounds()
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    d.add(w)
    renderPDF.draw(d, c, x, y)


def build():
    c = canvas.Canvas(OUT, pagesize=A4)
    c.setTitle("Autonomous Multi-UAV Search and Rescue: project poster")
    c.setAuthor(TEAM)
    c.setFillColor(BG)
    c.rect(0, 0, W, H, stroke=0, fill=1)

    # ------------------------------------------------------------ header band
    HB = 138
    c.setFillColor(PURPLE)
    c.rect(0, H - HB, W, HB, stroke=0, fill=1)
    # decorative squares, like the brief
    c.setFillColor(HexColor("#6A47C9"))
    for (sx, sy, s) in [(W - 62, H - 106, 24), (W - 90, H - 126, 16), (W - 40, H - 130, 13)]:
        c.roundRect(sx, sy, s, s, 3, stroke=0, fill=1)
    c.setFillColor(TEAL)
    c.circle(W - 70, H - 116, 2.6, stroke=0, fill=1)
    if os.path.isfile(LOGO):
        c.drawImage(ImageReader(LOGO), W - M - 104, H - 42, 104, 27)

    c.setFillColor(white)
    c.setFont("B", 8.5)
    c.drawString(M, H - 28, "UAV FINAL PROJECT  ·  AUTONOMOUS MISSION IN SIMULATION")
    c.setFillColor(TEAL)
    c.setFont("B", 27)
    c.drawString(M, H - 58, "Autonomous Multi-UAV")
    c.setFillColor(white)
    c.drawString(M, H - 85, "Search and Rescue")
    tw = pdfmetrics.stringWidth("Search and Rescue", "B", 27)
    c.setStrokeColor(TEAL)
    c.setLineWidth(3)
    c.line(M + tw + 12, H - 76, M + tw + 46, H - 76)
    sub = ParagraphStyle("sub", parent=body, fontSize=8.6, leading=11.4, textColor=white)
    para(c, "<b>Four drones find a missing person in the mountains by body heat, confirm the find with "
            "thermal and RGB photos, and replace a drone whose battery fails, with no pilot.</b>",
         M, H - 92, 400, sub)
    # tech chips
    x = M
    for chip in ["PX4 SITL", "Gazebo Harmonic", "ROS 2 Humble", "ros_gz_bridge", "YOLOv8n", "Python"]:
        cw = pdfmetrics.stringWidth(chip, "M", 7) + 12
        c.setFillColor(PURPLE_D)
        c.roundRect(x, H - 131, cw, 14, 7, stroke=0, fill=1)
        c.setFillColor(TEAL)
        c.setFont("M", 7)
        c.drawString(x + 6, H - 126.5, chip)
        x += cw + 5

    # ------------------------------------------------------------ row 1: problem / idea
    top = H - HB - 10
    colw = (W - 2 * M - GAP) / 2
    r1h = 106
    card(c, M, top - r1h, colw, r1h)
    y = heading(c, "The problem", M + 10, top - 9)
    bullets(c, [
        "<b>Time is critical.</b> Survival odds fall fast; foot searches take hours.",
        "<b>Hard terrain.</b> Steep slopes make low, safe flight difficult.",
        "<b>One drone is fragile.</b> Little coverage; the search stops when its battery dies.",
    ], M + 10, y, colw - 20)
    c.setFillColor(BG)
    c.roundRect(M + 10, top - r1h + 8, colw - 20, 22, 4, stroke=0, fill=1)
    para(c, "<b><font color='#4F28B5'>Different:</font></b> autonomous team, terrain-following flight, GPS "
            "from the thermal image, automatic backup, confirmation drone.",
         M + 15, top - r1h + 27.5, colw - 30, ParagraphStyle("df", parent=small, textColor=INK, fontSize=6.5, leading=8))

    x2 = M + colw + GAP
    card(c, x2, top - r1h, colw, r1h)
    y = heading(c, "Our idea: four drones, four roles", x2 + 10, top - 9)
    roles = [("Search west", "thermal sweeps, terrain-following at 20 m"),
             ("Search east", "thermal sweeps, terrain-following at 20 m"),
             ("Backup", "takes over a failed drone's remaining sweeps"),
             ("Confirmation", "thermal + 2 RGB photos, checked by YOLO")]
    for i, (name, desc) in enumerate(roles):
        ry = y - 6 - i * 19
        num_dot(c, x2 + 18, ry, i, ROLE[i], r=7.5)
        c.setFillColor(INK)
        c.setFont("B", 8)
        c.drawString(x2 + 32, ry + 1.5, f"Drone {i} · {name}")
        c.setFillColor(MUTED)
        c.setFont("R", 7)
        c.drawString(x2 + 32, ry - 7.5, desc)

    # ------------------------------------------------------------ row 2: map + mission flow
    top = top - r1h - GAP
    r2h = 162
    mw = 268
    card(c, M, top - r2h, mw, r2h)
    image(c, PHOTOS["map"], M + 6, top - r2h + 22, mw - 12, r2h - 28)
    para(c, "Replay of a full run: search lines, battery failure of drone 0, takeover by drone 2, "
            "detection and confirmation of the person (star).", M + 8, top - r2h + 19, mw - 16, small)

    fx = M + mw + GAP
    fw = W - M - fx
    card(c, fx, top - r2h, fw, r2h)
    y = heading(c, "Mission from start to finish", fx + 10, top - 9)
    steps = [("Launch", "One command starts everything; both search drones take off together from the "
                        "central launch site."),
             ("Search", "Terrain-following thermal sweeps of the west and east halves, lines 36 m apart."),
             ("Failure", "Drone 0's battery drains; PX4 failsafe lands it."),
             ("Takeover", "Drone 2 takes off and resumes from drone 0's last waypoint."),
             ("Detect", "Body heat found; the detector reports the person's GPS within about 2 m."),
             ("Confirm", "Drone 3 sees the body heat; YOLO finds the person in its RGB photos from "
                         "above and face to face; all drones fly home and land.")]
    sy = y - 2
    for i, (name, desc) in enumerate(steps):
        num_dot(c, fx + 18, sy - 5, i + 1, PURPLE, r=6.5)
        st = ParagraphStyle("st", parent=body, fontSize=7.1, leading=8.8)
        ny = para(c, f"<b>{name}.</b> {desc}", fx + 30, sy, fw - 40, st)
        sy = min(ny, sy - 13) - 3
    c.setStrokeColor(LINE)
    c.setLineWidth(0.6)
    c.line(fx + 10, sy + 1, fx + fw - 10, sy + 1)
    para(c, "<b><font color='#4F28B5'>Success</font></b> = person detected, confirmed by thermal + YOLO within a few metres, "
            "search survives the battery failure, every other drone lands on its pad.",
         fx + 10, sy - 3, fw - 20, ParagraphStyle("su", parent=body, fontSize=7, leading=8.8))

    # ------------------------------------------------------------ row 3: sensors and photos
    top = top - r2h - GAP
    r3h = 136
    card(c, M, top - r3h, W - 2 * M, r3h)
    y = heading(c, "Onboard sensors, YOLO and live ROS 2 data", M + 10, top - 9)
    lw = 196
    sensors = [("Thermal camera", "320 × 240 · 0.01 K", "finds body heat; the detector node computes the GPS"),
               ("Down RGB camera", "1280 × 960", "photo of the person from directly above"),
               ("Front RGB camera", "1280 × 960", "face-to-face photo of the person")]
    sy = y - 1
    for i, (name, spec, role) in enumerate(sensors):
        num_dot(c, M + 18, sy - 4, i + 1, TEAL, txt=PURPLE_D)
        c.setFillColor(INK)
        c.setFont("B", 7.8)
        c.drawString(M + 30, sy - 6, name)
        c.setFillColor(PURPLE)
        c.setFont("M", 6.6)
        c.drawString(M + 32 + pdfmetrics.stringWidth(name, "B", 7.8), sy - 6, spec)
        c.setFillColor(MUTED)
        c.setFont("R", 6.8)
        c.drawString(M + 30, sy - 14, role)
        sy -= 17.5
    # YOLO box: the team's person detector and its validation results
    by0 = top - r3h + 8
    card(c, M + 10, by0, lw - 6, sy - by0 + 2, fill=PURPLE, radius=4)
    c.setFillColor(TEAL)
    c.setFont("B", 7.6)
    c.drawString(M + 16, sy - 10, "YOLOv8n person detector")
    c.setFillColor(white)
    c.setFont("R", 6.1)
    c.drawString(M + 16, sy - 19.5, "trained by the team: 800 sim images · 50 epochs · 6.5 MB")
    mets = [("99.9%", "precision"), ("100%", "recall"), ("100%", "mAP50"), ("79.9%", "mAP50-95")]
    mw_ = (lw - 18) / 4
    for i, (v, lab) in enumerate(mets):
        mx = M + 13 + i * mw_ + mw_ / 2
        c.setFillColor(TEAL)
        c.setFont("B", 9.5)
        c.drawCentredString(mx, by0 + 12, v)
        c.setFillColor(white)
        c.setFont("R", 5.6)
        c.drawCentredString(mx, by0 + 4.5, lab)

    px = M + lw + 12
    pw = (W - M - 10 - px - 2 * 8) / 3
    ph = pw * 0.75
    cap = ParagraphStyle("cap", parent=small, alignment=TA_CENTER, fontSize=6.8, leading=8.4, textColor=INK)
    for i, (k, label) in enumerate([("thermal", "<b>Thermal</b> · drone 3 confirms"),
                                    ("above", "<b>RGB from above</b> · down camera"),
                                    ("face", "<b>RGB face to face</b> · front camera")]):
        ix = px + i * (pw + 8)
        iy = top - 26 - ph
        image(c, PHOTOS[k], ix, iy, pw, ph)
        c.setStrokeColor(ROLE[3] if k == "thermal" else HexColor("#3CCF7A"))
        c.setLineWidth(1.2)
        c.roundRect(ix, iy, pw, ph, 4, stroke=1, fill=0)
        if k in YOLO_CONF:
            label += f"<br/><font color='#1E9E55'><b>YOLO: person {YOLO_CONF[k]:.2f}</b></font>"
        else:
            label += "<br/><font color='#B26A00'><b>body heat 35.2 °C</b></font>"
        para(c, label, ix, iy - 3, pw, cap)

    # ------------------------------------------------------------ row 4: integration + control
    top = top - r3h - GAP
    r4h = 110
    iw_ = 300
    card(c, M, top - r4h, iw_, r4h)
    y = heading(c, "System integration", M + 10, top - 9)
    boxes = [("Gazebo Harmonic", "world, physics, cameras"), ("PX4 SITL × 4", "flight control, failsafes"),
             ("Mission scripts", "pymavlink missions"), ("ros_gz_bridge", "cameras into ROS 2"),
             ("thermal_detector × 4", "ROS 2 nodes"), ("sar_coordinator", "targets, backup, recall")]
    bw, bh = 84, 26
    for i, (t1, t2) in enumerate(boxes):
        bx = M + 12 + (i % 3) * (bw + 12)
        by = y - 2 - bh - (i // 3) * (bh + 12)
        card(c, bx, by, bw, bh, fill=BG, radius=4, stroke=LINE)
        c.setFillColor(PURPLE)
        c.setFont("B", 6.9)
        c.drawCentredString(bx + bw / 2, by + bh - 10.5, t1)
        c.setFillColor(MUTED)
        c.setFont("R", 6.1)
        c.drawCentredString(bx + bw / 2, by + 5.5, t2)
        if i % 3 < 2:   # arrow to the right
            ax = bx + bw + 1.5
            c.setStrokeColor(PURPLE)
            c.setLineWidth(0.9)
            c.line(ax, by + bh / 2, ax + 8.5, by + bh / 2)
            c.setFillColor(PURPLE)
            p = c.beginPath()
            p.moveTo(ax + 10, by + bh / 2)
            p.lineTo(ax + 6.5, by + bh / 2 + 2.4)
            p.lineTo(ax + 6.5, by + bh / 2 - 2.4)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
    # vertical link: Gazebo -> bridge, coordinator -> PX4 (MAVLink)
    c.setStrokeColor(PURPLE)
    c.setDash(2, 1.5)
    gx = M + 12 + bw / 2
    c.line(gx, y - 2 - bh, gx, y - 2 - bh - 12)
    cx_ = M + 12 + 2 * (bw + 12) + bw / 2
    c.line(cx_, y - 2 - bh, cx_, y - 2 - bh - 12)
    c.setDash()
    para(c, "Coordinator commands PX4 over MAVLink · live web dashboard on port 8080",
         M + 10, top - r4h + 15, iw_ - 20, ParagraphStyle("ic", parent=small, fontSize=6.4, leading=7.8))

    cx2 = M + iw_ + GAP
    cw2 = W - M - cx2
    card(c, cx2, top - r4h, cw2, r4h)
    y = heading(c, "Autonomous control", cx2 + 10, top - 9)
    bullets(c, [
        "<b>Search plan:</b> every waypoint at terrain + 20 m; climbs limited to 80 % of PX4 limits.",
        "<b>Missions:</b> upload, arm, start from item 0, fly at 10 m/s, land on the pad.",
        "<b>Confirmation:</b> about 1 s after a detection drone 3 launches; new finds join its trip in "
        "the air.",
        "<b>Backup:</b> failsafe, lost link or early disarm hands the remaining sweeps to drone 2.",
        "<b>Recall:</b> once the person is found, all drones fly home and land.",
    ], cx2 + 10, y, cw2 - 20, gap=1.0,
        style=ParagraphStyle("bc", parent=bullet, fontSize=7, leading=8.8))

    # ------------------------------------------------------------ row 5: results band
    top = top - r4h - GAP
    r5h = 40
    c.setFillColor(PURPLE)
    c.roundRect(M, top - r5h, W - 2 * M, r5h, 6, stroke=0, fill=1)
    stats = [("≈1 m", "position error of the confirmed person"), ("1 s", "from detection to confirmation launch"),
             ("6 ms", "from battery failsafe to backup takeover"), ("5 min", "flying time for the 120 m search area")]
    sw = (W - 2 * M) / 4
    for i, (big, lab) in enumerate(stats):
        sx = M + i * sw + sw / 2
        c.setFillColor(TEAL)
        c.setFont("B", 17)
        c.drawCentredString(sx, top - 20, big)
        c.setFillColor(white)
        c.setFont("R", 6.6)
        c.drawCentredString(sx, top - 32, lab)
        if i:
            c.setStrokeColor(HexColor("#6A47C9"))
            c.setLineWidth(0.6)
            c.line(M + i * sw, top - 10, M + i * sw, top - r5h + 10)

    # ------------------------------------------------------------ row 6: challenges, team, QR codes
    top = top - r5h - GAP
    r6h = top - 20
    chw = 238
    card(c, M, top - r6h, chw, r6h)
    y = heading(c, "Challenges we solved", M + 10, top - 9, size=11)
    chals = [("False alarm from a failing drone", "ignore its detections"),
             ("PX4 skipped the mission", "start it from item 0"),
             ("Settings survived restarts", "reset PX4 each run"),
             ("Slow simulation in a VM", "cameras render on demand")]
    for i, (prob, fix) in enumerate(chals):
        ly = y - 7 - i * 13.5
        c.setFillColor(INK)
        c.setFont("B", 6.9)
        c.drawString(M + 10, ly, prob)
        c.setFillColor(PURPLE)
        c.setFont("M", 6.6)
        c.drawRightString(M + chw - 10, ly, fix)
        if i < len(chals) - 1:
            c.setStrokeColor(LINE)
            c.setLineWidth(0.5)
            c.line(M + 10, ly - 4.5, M + chw - 10, ly - 4.5)

    tx = M + chw + GAP
    tw_ = 150
    card(c, tx, top - r6h, tw_, r6h, fill=PURPLE)
    c.setFillColor(TEAL)
    c.setFont("B", 11)
    c.drawString(tx + 10, top - 20, "Team")
    c.setFillColor(white)
    c.setFont("M", 7.6)
    for i, name in enumerate(TEAM_MEMBERS):
        num_dot(c, tx + 15, top - 30.5 - i * 11, i + 1, TEAL, r=4.3, txt=PURPLE_D, size=5.8)
        c.setFillColor(white)
        c.setFont("M", 7.5)
        c.drawString(tx + 24, top - 33 - i * 11, name)
    iy = top - 33 - len(TEAM_MEMBERS) * 11 - 3
    c.setStrokeColor(HexColor("#6A47C9"))
    c.setLineWidth(0.6)
    c.line(tx + 10, iy + 4, tx + tw_ - 10, iy + 4)
    c.setFillColor(TEAL)
    c.setFont("B", 6.6)
    c.drawString(tx + 10, iy - 5.5, "INSTRUCTOR")
    c.setFillColor(white)
    c.setFont("M", 7.5)
    c.drawString(tx + 10 + pdfmetrics.stringWidth("INSTRUCTOR", "B", 6.6) + 5, iy - 5.5, INSTRUCTOR)

    qx = tx + tw_ + GAP
    qw = W - M - qx
    card(c, qx, top - r6h, qw, r6h)
    qs = min(r6h - 26, (qw - 30) / 2)
    for i, (label, url) in enumerate([("Demo video", VIDEO_URL), ("GitHub repo", REPO_URL)]):
        bx = qx + 10 + i * (qs + 10)
        qr_code(c, url, bx, top - 8 - qs, qs)
        c.setFillColor(PURPLE)
        c.setFont("B", 7.4)
        c.drawCentredString(bx + qs / 2, top - qs - 18, label)

    # ------------------------------------------------------------ footer
    c.setFillColor(MUTED)
    c.setFont("R", 7)
    c.drawCentredString(W / 2, 8, "Autonomous Multi-UAV Search and Rescue · PX4 SITL · Gazebo Harmonic · ROS 2 Humble")
    c.showPage()
    c.save()


if __name__ == "__main__":
    build()
    subprocess.run(["pdftoppm", "-r", "110", "-png", "-singlefile", OUT, OUT[:-4]], check=False)
    print(OUT)
