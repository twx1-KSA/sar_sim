#!/usr/bin/env python3
"""Record the live SAR dashboard to an MP4 with headless Firefox (no screen needed, works under
Wayland and with the Firefox snap).

    python3 ~/sar_sim/tools/record_dashboard.py                      # real time, Ctrl+C to stop
    python3 ~/sar_sim/tools/record_dashboard.py --speed 4 -o demo.mp4  # 4x faster playback

Firefox is driven through geckodriver (WebDriver over HTTP): it opens the dashboard and the script
takes screenshots in a loop, timed by the wall clock, and pipes them into ffmpeg.
Needs: Firefox + geckodriver (both in the Firefox snap), ffmpeg (system, or pip3 install --user
imageio-ffmpeg). The dashboard must be running (python3 ~/sar_sim/dashboard/sar_dashboard.py).
"""
import argparse
import base64
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WebDriver:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.sid = None

    def call(self, method, path, body=None, timeout=60):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["value"]

    def start(self, width, height):
        caps = {"capabilities": {"alwaysMatch": {"moz:firefoxOptions": {
            "args": ["-headless", f"--width={width}", f"--height={height}"]}}}}
        self.sid = self.call("POST", "/session", caps, timeout=120)["sessionId"]
        self.call("POST", f"/session/{self.sid}/window/rect", {"width": width, "height": height})
        # Make the page area (not the window) the requested size.
        inner = self.call("POST", f"/session/{self.sid}/execute/sync",
                          {"script": "return [window.innerWidth, window.innerHeight];", "args": []})
        self.call("POST", f"/session/{self.sid}/window/rect",
                  {"width": width + (width - inner[0]), "height": height + (height - inner[1])})

    def get(self, url):
        self.call("POST", f"/session/{self.sid}/url", {"url": url})

    def screenshot(self):
        return base64.b64decode(self.call("GET", f"/session/{self.sid}/screenshot"))

    def quit(self):
        if self.sid:
            try:
                self.call("DELETE", f"/session/{self.sid}", timeout=10)
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--output", default=os.path.expanduser(
        f"~/sar_sim/missions/dashboard_{time.strftime('%Y%m%d_%H%M%S')}.mp4"))
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--size", default="1600x900")
    ap.add_argument("--fps", type=int, default=10, help="frames per second of the video")
    ap.add_argument("--speed", type=float, default=1.0, help="playback speed-up (e.g. 4 = 4x faster)")
    ap.add_argument("--duration", type=float, default=0, help="stop after this many seconds (0 = Ctrl+C)")
    args = ap.parse_args()
    width, height = map(int, args.size.split("x"))

    try:
        urllib.request.urlopen(args.url, timeout=5)
    except Exception:
        sys.exit(f"dashboard not reachable at {args.url}; start sar_dashboard.py first")

    port = free_port()
    gecko = subprocess.Popen(["geckodriver", "--port", str(port)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    wd = WebDriver(port)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    ff = None
    stop = {"now": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    frames = 0
    try:
        wd.start(width, height)
        wd.get(args.url)
        time.sleep(4)                              # let the page connect and draw
        ff = subprocess.Popen([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                               "-f", "image2pipe", "-framerate", str(args.fps), "-i", "-",
                               "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                                      f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
                               "-c:v", "libx264", "-preset", "veryfast", args.output],
                              stdin=subprocess.PIPE)
        interval = args.speed / args.fps           # wall-clock seconds per video frame
        t0 = time.time()
        print(f"recording {args.url} -> {args.output} ({args.fps} fps, {args.speed:g}x); Ctrl+C to stop",
              flush=True)
        last = None
        while not stop["now"] and (args.duration <= 0 or time.time() - t0 < args.duration):
            shot = wd.screenshot()
            due = int((time.time() - t0) / interval) + 1   # frames the timeline needs by now
            if last is None:
                due = max(due, 1)
            while frames < due:                    # repeat the frame if screenshots were slow
                ff.stdin.write(shot)
                frames += 1
            last = shot
            nxt = t0 + frames * interval
            time.sleep(max(0.0, nxt - time.time()))
    finally:
        if ff:
            ff.stdin.close()
            ff.wait()
        wd.quit()
        gecko.terminate()
    print(f"dashboard video saved: {args.output} ({frames} frames, {frames / args.fps:.0f} s)")


if __name__ == "__main__":
    main()
