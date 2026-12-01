#!/usr/bin/env python3
"""Photo poster (A4): the SAR project told mostly with pictures, plus the main facts.
Same style, team, QR codes and logo as build_poster.py (edit those there).

    python3 ~/sar_sim/docs/build_poster_photos.py     # -> ~/sar_sim/docs/SAR_poster_photos.pdf (+ .png)
"""

import os
import subprocess

from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

import build_poster as bp
from build_poster import (BG, INK, LINE, MUTED, PURPLE, PURPLE_D, ROLE, TEAL, W, H, card, image, num_dot,
                          para, qr_code)

HERE = bp.HERE
OUT = os.path.join(HERE, "SAR_poster_photos.pdf")
PI = os.path.join(HERE, "poster_images")
DI = os.path.join(HERE, "deck_images")
YT = os.path.join(bp.SAR, "yolo_model", "training")


def pick(*paths):
    return next(p for p in paths if os.path.isfile(p))


PH = {
    "dashboard": pick(os.path.join(PI, "dashboard.png"), os.path.join(DI, "dashboard.png")),
    "map": pick(os.path.join(PI, "map.png"), os.path.join(DI, "map_final.png")),
    "thermal": pick(os.path.join(PI, "thermal.png"), os.path.join(DI, "thermal_zoom.png")),
    "above": pick(os.path.join(PI, "above.png"), os.path.join(DI, "closeup_zoom.png")),
    "face": pick(os.path.join(PI, "face.png"), os.path.join(DI, "closeup_zoom.png")),
    "world": pick(os.path.join(PI, "world.png"), os.path.join(DI, "front_view.png")),
    "cameras": os.path.join(DI, "cameras_grid.png"),
    "plan": os.path.join(DI, "plan.png"),
    "yolo_val": pick(os.path.join(PI, "yolo_val.png"), os.path.join(YT, "val_batch0_pred.jpg")),
    "yolo_curve": pick(os.path.join(PI, "yolo_curve.png"), os.path.join(YT, "results.png")),
}

M = 18
GAP = 7
cap = ParagraphStyle("cap", fontName="R", fontSize=6.7, leading=8.2, textColor=MUTED)


def title(c, text, x, top, size=11.5, color=PURPLE):
    c.setFillColor(color)
    c.setFont("B", size)
    c.drawString(x, top - size, text)
    return top - size - 5


def photo(c, key, x, y, w, h, label=None, tag=None, tag_color=None, border=None):
    """Photo filling (x, y, w, h); optional caption strip at the bottom and a corner tag."""
    image(c, PH[key], x, y, w, h, radius=5)
    if border:
        c.setStrokeColor(border)
        c.setLineWidth(1.4)
        c.roundRect(x, y, w, h, 5, stroke=1, fill=0)
    if label:
        c.saveState()
        p = c.beginPath()
        p.roundRect(x, y, w, h, 5)
        c.clipPath(p, stroke=0, fill=0)
        c.setFillColor(HexColor("#140B33"))
        c.setFillAlpha(0.78)
        c.rect(x, y, w, 15, stroke=0, fill=1)
        c.restoreState()
        c.setFillColor(white)
        c.setFont("M", 7)
        c.drawString(x + 6, y + 5, label)
    if tag:
        tw = pdfmetrics.stringWidth(tag, "B", 6.8) + 10
        c.setFillColor(tag_color or TEAL)
        c.roundRect(x + w - tw - 5, y + h - 16, tw, 11, 5.5, stroke=0, fill=1)
        c.setFillColor(PURPLE_D if (tag_color or TEAL) == TEAL else white)
        c.setFont("B", 6.8)
        c.drawCentredString(x + w - tw / 2 - 5, y + h - 12.5, tag)


def build():
    c = canvas.Canvas(OUT, pagesize=(W, H))
    c.setTitle("Autonomous Multi-UAV Search and Rescue: photo poster")
    c.setAuthor(bp.TEAM)
    c.setFillColor(BG)
    c.rect(0, 0, W, H, stroke=0, fill=1)

    # ------------------------------------------------------------ header
    HB = 104
    c.setFillColor(PURPLE)
    c.rect(0, H - HB, W, HB, stroke=0, fill=1)
    c.setFillColor(HexColor("#6A47C9"))
    for sx, sy, s in [(W - 58, H - 92, 20), (W - 82, H - 100, 12)]:
        c.roundRect(sx, sy, s, s, 3, stroke=0, fill=1)
    if os.path.isfile(bp.LOGO):
        c.drawImage(ImageReader(bp.LOGO), W - M - 100, H - 38, 100, 26)
    c.setFillColor(white)
    c.setFont("B", 8)
    c.drawString(M, H - 24, "UAV FINAL PROJECT  ·  AUTONOMOUS MISSION IN SIMULATION")
    c.setFillColor(TEAL)
    c.setFont("B", 21)
    c.drawString(M, H - 50, "Autonomous Multi-UAV")
    tw = pdfmetrics.stringWidth("Autonomous Multi-UAV ", "B", 21)
    c.setFillColor(white)
    c.drawString(M + tw, H - 50, "Search and Rescue")
    para(c, "<b>Four drones find a missing person in the mountains by body heat, confirm the find with a "
            "thermal photo, two RGB photos and YOLO, and replace a failed drone, with no pilot.</b>",
         M, H - 57, 440, ParagraphStyle("sub", fontName="R", fontSize=8.2, leading=10.6, textColor=white))
    x = M
    for chip in ["PX4 SITL", "Gazebo Harmonic", "ROS 2 Humble", "ros_gz_bridge", "YOLOv8n", "Python"]:
        cw = pdfmetrics.stringWidth(chip, "M", 6.8) + 12
        c.setFillColor(PURPLE_D)
        c.roundRect(x, H - 96, cw, 13, 6.5, stroke=0, fill=1)
        c.setFillColor(TEAL)
        c.setFont("M", 6.8)
        c.drawString(x + 6, H - 92, chip)
        x += cw + 4

    # ------------------------------------------------------------ hero: live dashboard + stats
    top = H - HB - GAP
    hh = 186
    hw = hh * 16 / 9
    photo(c, "dashboard", M, top - hh, hw, hh,
          label="Live dashboard: drone positions, flight paths, confirmation photos and events")
    sx = M + hw + GAP
    sw = W - M - sx
    stats = [("4", "drones, 4 roles"), ("≈1 m", "position error of the person"),
             ("1 s", "detection to confirmation launch"), ("6 ms", "failure to backup takeover")]
    th = (hh - 3 * 5) / 4
    for i, (big, lab) in enumerate(stats):
        ty = top - (i + 1) * th - i * 5
        card(c, sx, ty, sw, th, fill=PURPLE if i % 2 == 0 else PURPLE_D, radius=5)
        c.setFillColor(TEAL)
        c.setFont("B", 18)
        c.drawCentredString(sx + sw / 2, ty + th / 2 - 1, big)
        c.setFillColor(white)
        c.setFont("R", 6.6)
        c.drawCentredString(sx + sw / 2, ty + 7, lab)

    # ------------------------------------------------------------ confirmation photos
    top = top - hh - GAP
    rh = 152
    card(c, M, top - rh, W - 2 * M, rh)
    y = title(c, "Confirmation: 1 thermal + 2 RGB photos, checked by YOLO", M + 9, top - 8)
    pw = (W - 2 * M - 18 - 2 * 6) / 3
    ph = rh - 34
    yc = bp.YOLO_CONF
    items = [("thermal", "Thermal camera · body heat", "35.2 °C", ROLE[3]),
             ("above", "Down RGB camera · from above", f"YOLO person {yc['above']:.2f}", HexColor("#2DBE6C")),
             ("face", "Front RGB camera · face to face", f"YOLO person {yc['face']:.2f}", HexColor("#2DBE6C"))]
    for i, (k, lab, tag, col) in enumerate(items):
        px = M + 9 + i * (pw + 6)
        photo(c, k, px, y - ph - 1, pw, ph, label=lab, tag=tag, tag_color=col, border=col)

    # ------------------------------------------------------------ the mission in pictures
    top = top - rh - GAP
    rh = 150
    card(c, M, top - rh, W - 2 * M, rh)
    y = title(c, "The mission", M + 9, top - 8)
    steps = ["Launch together", "Search by heat", "Battery fails", "Backup takes over", "Person found",
             "Confirm + YOLO", "All land"]
    sx = M + 9 + pdfmetrics.stringWidth("The mission", "B", 11.5) + 12
    for i, s in enumerate(steps):
        sw_ = pdfmetrics.stringWidth(s, "M", 6.7) + 22
        num_dot(c, sx + 6, top - 14.5, i + 1, PURPLE, r=5.5, size=6.3)
        c.setFillColor(INK)
        c.setFont("M", 6.7)
        c.drawString(sx + 14, top - 17, s)
        sx += sw_
    ph = rh - 32
    widths = [ph * 1.0, ph * 16 / 9]
    rest = W - 2 * M - 18 - 2 * 6 - sum(widths)
    xs = M + 9
    for key, w_, lab in [("plan", widths[0], "Search plan"),
                         ("map", widths[1], "Full run: failure, takeover, person found (star)"),
                         ("cameras", rest, "4 drones × 4 live ROS 2 camera feeds")]:
        photo(c, key, xs, top - rh + 8, w_, ph, label=lab)
        xs += w_ + 6

    # ------------------------------------------------------------ YOLO + world
    top = top - rh - GAP
    rh = 128
    yw = 330
    card(c, M, top - rh, yw, rh)
    y = title(c, "YOLOv8n person detector (trained by the team)", M + 9, top - 8, size=10.5)
    ph = rh - 30
    vw = ph * 1920 / 1464 * 0.62
    photo(c, "yolo_val", M + 9, top - rh + 8, ph * 1.31, ph, label="Validation: boxes + confidence")
    mx = M + 9 + ph * 1.31 + 8
    mets = [("99.9%", "precision"), ("100%", "recall"), ("100%", "mAP50"), ("79.9%", "mAP50-95")]
    mw = (M + yw - 9 - mx - 6) / 2
    for i, (v, lab) in enumerate(mets):
        bx = mx + (i % 2) * (mw + 6)
        by = top - 30 - (i // 2) * 34
        card(c, bx, by - 24, mw, 30, fill=BG, radius=4)
        c.setFillColor(PURPLE)
        c.setFont("B", 13)
        c.drawCentredString(bx + mw / 2, by - 8, v)
        c.setFillColor(MUTED)
        c.setFont("R", 6.2)
        c.drawCentredString(bx + mw / 2, by - 19, lab)
    para(c, "800 simulator images · 50 epochs · 6.5 MB · runs on CPU in about 0.1 s per photo",
         mx, top - rh + 30, M + yw - 9 - mx, cap)

    wx = M + yw + GAP
    ww = W - M - wx
    photo(c, "world", wx, top - rh, ww, rh, label="Gazebo world: 500 m mountain, real GPS origin")

    # ------------------------------------------------------------ team + roles + QR
    top = top - rh - GAP
    rh = top - 20
    tw_ = 200
    card(c, M, top - rh, tw_, rh, fill=PURPLE)
    c.setFillColor(TEAL)
    c.setFont("B", 10.5)
    c.drawString(M + 10, top - 17, "Team")
    for i, name in enumerate(bp.TEAM_MEMBERS):
        num_dot(c, M + 15, top - 28 - i * 11, i + 1, TEAL, r=4.3, txt=PURPLE_D, size=5.8)
        c.setFillColor(white)
        c.setFont("M", 7.6)
        c.drawString(M + 24, top - 30.5 - i * 11, name)
    c.setFillColor(TEAL)
    c.setFont("B", 6.6)
    c.drawString(M + 112, top - 28, "INSTRUCTOR")
    c.setFillColor(white)
    c.setFont("M", 7.6)
    c.drawString(M + 112, top - 39, bp.INSTRUCTOR)

    rx = M + tw_ + GAP
    rw = 200
    card(c, rx, top - rh, rw, rh)
    c.setFillColor(PURPLE)
    c.setFont("B", 10.5)
    c.drawString(rx + 10, top - 17, "Four drones, four roles")
    roles = ["Search west", "Search east", "Backup", "Confirmation"]
    for i, r in enumerate(roles):
        bx = rx + 10 + (i % 2) * 92
        by = top - 30 - (i // 2) * 13
        num_dot(c, bx + 5, by + 2.5, i, ROLE[i], r=5, size=6)
        c.setFillColor(INK)
        c.setFont("M", 7.2)
        c.drawString(bx + 14, by, r)

    qx = rx + rw + GAP
    qw = W - M - qx
    card(c, qx, top - rh, qw, rh)
    qs = min(rh - 20, (qw - 24) / 2)
    for i, (label, url) in enumerate([("Demo video", bp.VIDEO_URL), ("GitHub", bp.REPO_URL)]):
        bx = qx + 8 + i * (qs + 8)
        qr_code(c, url, bx, top - 4 - qs, qs)
        c.setFillColor(PURPLE)
        c.setFont("B", 6.8)
        c.drawCentredString(bx + qs / 2, top - qs - 12, label)

    c.setFillColor(MUTED)
    c.setFont("R", 6.6)
    c.drawCentredString(W / 2, 8, "Autonomous Multi-UAV Search and Rescue · PX4 SITL · Gazebo Harmonic · ROS 2 "
                                  "Humble · YOLOv8n")
    c.showPage()
    c.save()


if __name__ == "__main__":
    build()
    subprocess.run(["pdftoppm", "-r", "110", "-png", "-singlefile", OUT, OUT[:-4]], check=False)
    print(OUT)
