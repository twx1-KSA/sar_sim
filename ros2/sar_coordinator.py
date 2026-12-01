#!/usr/bin/env python3
"""SAR mission coordinator: turns detections into targets and sends the confirmation drone.

- Listens to /sar/detections (JSON from every drone's thermal_detector).
- Merges sightings within `merge_radius_m` into one target (T1, T2, ...), even across drones.
- For new targets, launches the confirmation drone (PX4 instance `confirm_drone`):
    takeoff -> terrain-following transit at `transit_agl` -> descend to `confirm_agl` over the
    target -> hover `loiter_s` seconds -> climb back -> next target or home -> land.
  All targets waiting at launch time are visited in one sortie (nearest first).
- The target is "confirmed" when the confirmation drone's own detector reports a sighting within
  `confirm_radius_m` of it; otherwise "not_found" after the hover. Photos for each target: the
  confirmation drone's thermal frame, an RGB photo from directly above (down camera, taken while
  hovering) and a face-to-face RGB photo (front camera): after the hover the drone drops to
  `face_agl` beside the person, `face_dist_m` away, turns to face them, holds `face_hold_s`
  seconds for the photo, then climbs back.
- YOLO check (team's YOLOv8n person model, yolo_model/weights/best.onnx): both RGB photos go
  through it and are saved with the box and confidence drawn on. With the model, a target is
  "confirmed" only when drone 3's thermal camera sees it AND YOLO finds a person in one of the
  RGB photos; thermal without a YOLO person ends as "thermal_only". Without the model (or with
  yolo_check:=false) the thermal sighting alone confirms, as before.
- Publishes every target status change on /sar/targets (JSON).
- Watches the search drones (`primaries`). If one is lost (no heartbeat), leaves mission mode
  (failsafe RTL/LAND) or disarms before finishing, the backup drone (`backup_drone`) flies from
  its pad to the last waypoint the failed drone reached and completes the remaining sweeps.
  Fleet events are published on /sar/fleet (JSON).
- With `stop_after_targets` = N > 0, the search stops when the N-th person (target) is found:
  every searching drone, and the backup if it is flying a takeover, gets a terrain-following
  route home and lands on its pad. The confirmation drone still confirms the targets.

Run (simulation, sar_bringup with the confirmation drone included, e.g. drones:=0,1,3):
    python3 ~/sar_sim/ros2/sar_coordinator.py
    python3 ~/sar_sim/ros2/sar_coordinator.py --ros-args -p confirm_drone:=3
"""

import json
import math
import os
import threading
import time
from datetime import datetime, timezone

import numpy as np
import rclpy
import rclpy.parameter
from PIL import Image as PILImage
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import String

from sar_geo import GeoRef, Terrain
from sar_mission import MAV, Vehicle, plan_route


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Target:
    def __init__(self, num, east, north, alt, det):
        self.id = f"T{num}"
        self.east, self.north, self.alt = east, north, alt
        self.status = "unconfirmed"  # -> confirming -> confirmed | not_found
        self.reports = [det["detection_id"]]
        self.drones = {det["drone_id"]}
        self.first_detected = utc_now()
        self.confirmed_at = None
        self.confirm_detection = None
        self.thermal_image = det.get("image_ref", "")
        self.rgb_closeup = ""        # RGB from directly above (down camera)
        self.rgb_face = ""           # RGB face to face (front camera)
        self.confirm_thermal = ""    # the confirmation drone's own thermal frame
        self.thermal_seen = False    # drone 3's thermal camera saw it
        self.yolo = {}               # "above"/"face" -> best person confidence (0.0 = none found)
        self.peak_c = det.get("peak_temperature_c")

    def to_json(self, geo):
        lat, lon = geo.geo_from_enu(self.east, self.north)
        return json.dumps({
            "target_id": self.id,
            "status": self.status,
            "latitude": round(lat, 7),
            "longitude": round(lon, 7),
            "altitude_amsl_m": round(self.alt, 1),
            "reported_by": self.reports,
            "drones": sorted(self.drones),
            "first_detected_utc": self.first_detected,
            "confirmed_utc": self.confirmed_at,
            "confirm_detection": self.confirm_detection,
            "thermal_image": self.thermal_image,
            "rgb_closeup": self.rgb_closeup,
            "rgb_face": self.rgb_face,
            "confirm_thermal": self.confirm_thermal,
            "thermal_seen": self.thermal_seen,
            "yolo_above": self.yolo.get("above"),
            "yolo_face": self.yolo.get("face"),
            "peak_temperature_c": self.peak_c,
        })


class Coordinator(Node):
    def __init__(self):
        super().__init__("sar_coordinator",
                         parameter_overrides=[rclpy.parameter.Parameter("use_sim_time", value=True)])
        p = self.declare_parameter
        self.confirm_drone = p("confirm_drone", 3).value
        self.merge_radius = p("merge_radius_m", 10.0).value
        self.confirm_radius = p("confirm_radius_m", 6.0).value
        self.transit_agl = p("transit_agl", 25.0).value     # above the 12 m search layer
        self.confirm_agl = p("confirm_agl", 10.0).value
        self.loiter_s = p("loiter_s", 20.0).value
        self.speed = p("speed", 6.0).value
        # Face-to-face photo: after the overhead hover, stand off `face_dist_m` from the person at
        # `face_agl` above the highest ground in between, facing them. face_bearing_deg is the
        # side to stand on (degrees from north, from the person); -1 picks the side automatically
        # (the one that puts the camera closest to the person's eye level).
        self.face_dist = p("face_dist_m", 7.0).value
        self.face_agl = p("face_agl", 3.0).value
        self.face_hold = p("face_hold_s", 6.0).value
        self.face_bearing = p("face_bearing_deg", -1.0).value
        self.person_det = None
        if p("yolo_check", True).value:
            from sar_person_rgb import PersonDetector
            self.person_det = PersonDetector.load(p("yolo_model", "").value or None,
                                                  conf=p("yolo_conf", 0.35).value,
                                                  log=self.get_logger().info)
        self.out_dir = os.path.expanduser(p("output_dir", "~/sar_sim/detections").value)
        # Backup drone: takes over a search drone's remaining sweeps if that drone fails.
        self.backup_drone = p("backup_drone", 2).value          # -1 disables
        self.primaries = dict(item.split(":") for item in p("primaries", "0:west,1:east").value.split(","))
        self.search_agl = p("search_agl", 12.0).value
        self.search_speed = p("search_speed", 5.0).value
        # Backup transit: lower than the confirmation drone's transit_agl (keeps them apart) and
        # allowed to climb steeply while flying (PX4 slows horizontally to hold its climb rate),
        # so it leaves the pad sooner instead of first climbing straight up.
        self.backup_transit_agl = p("backup_transit_agl", 28.0).value
        self.backup_climb_deg = p("backup_climb_deg", 30.0).value
        self.hb_timeout = p("heartbeat_timeout_s", 5.0).value
        # Stop the search once this many people (targets) are found: search drones and an active
        # backup fly home (terrain-following) and land on their pads. 0 = search the whole area.
        self.stop_after = p("stop_after_targets", 0).value
        self.recall = False
        # Search drones that failed: their detections are ignored. During a failsafe descent the
        # drone is low, tilted and braking, so a thermal sighting is projected to the wrong place
        # (seen: 15-45 m off), and one false target would stop the whole search.
        self.failed_drones = set()
        os.makedirs(self.out_dir, exist_ok=True)

        self.geo = GeoRef()
        self.terrain = Terrain()
        self.lock = threading.Lock()
        self.targets = []
        self.next_num = 1
        self.want_closeup = None      # (target, "down"|"front"): RGB frame to grab (sortie thread)
        self.closeup_sub = None
        self.closeup_topic = None

        self.create_subscription(String, "/sar/detections", self.on_detection, 50)
        self.pub = self.create_publisher(String, "/sar/targets", 10)
        self.create_timer(0.5, self.manage_closeup_sub)

        self.vehicle = Vehicle(self.confirm_drone, 14600 + self.confirm_drone, 14610 + self.confirm_drone)
        self.vehicle.wait_position()
        self.climb = self.vehicle.get_param("MPC_Z_V_AUTO_UP", 3.0)
        self.descent = self.vehicle.get_param("MPC_Z_V_AUTO_DN", 1.5)
        pos = self.vehicle.pos
        self.pad = self.geo.enu_from_geo(pos.lat * 1e-7, pos.lon * 1e-7)
        self.get_logger().info(f"confirmation drone {self.confirm_drone} ready on pad at "
                               f"E {self.pad[0]:.1f} N {self.pad[1]:.1f}")
        threading.Thread(target=self.sortie_loop, daemon=True).start()
        self.fleet_pub = self.create_publisher(String, "/sar/fleet", 10)
        self.takeovers = []          # (primary_id, region, last_seq, reason) waiting for the backup
        if self.backup_drone >= 0:
            self.backup = Vehicle(self.backup_drone, 14600 + self.backup_drone, 14610 + self.backup_drone)
            self.backup.wait_position()
            bp = self.backup.pos
            self.backup_pad = self.geo.enu_from_geo(bp.lat * 1e-7, bp.lon * 1e-7)
            self.get_logger().info(f"backup drone {self.backup_drone} ready on pad at "
                                   f"E {self.backup_pad[0]:.1f} N {self.backup_pad[1]:.1f}")
            threading.Thread(target=self.backup_loop, daemon=True).start()
            for pid, region in self.primaries.items():
                threading.Thread(target=self.watch_primary, args=(int(pid), region), daemon=True).start()

    # ------------------------------------------------------------------ targets

    def publish(self, t, note):
        self.pub.publish(String(data=t.to_json(self.geo)))
        self.get_logger().info(f"{t.id} {t.status.upper()}: {note}")

    def on_detection(self, msg):
        det = json.loads(msg.data)
        east, north = self.geo.enu_from_geo(det["latitude"], det["longitude"])
        alt = det["altitude_amsl_m"]
        with self.lock:
            if det["drone_id"] in self.failed_drones:
                self.get_logger().info(f"ignored {det['detection_id']} at E {east:.1f} N {north:.1f}: "
                                       f"drone {det['drone_id']} has failed (unreliable camera angle)")
                return
            near = [t for t in self.targets
                    if math.hypot(t.east - east, t.north - north) < self.merge_radius]
            t = min(near, key=lambda t: math.hypot(t.east - east, t.north - north)) if near else None

            if det["drone_id"] == self.confirm_drone:
                if t is not None and t.status in ("unconfirmed", "confirming") and not t.thermal_seen:
                    t.thermal_seen = True
                    t.status = "confirming"
                    t.confirm_detection = det["detection_id"]
                    t.thermal_image = det.get("image_ref") or t.thermal_image
                    t.confirm_thermal = det.get("image_ref") or ""
                    # The confirmation drone sees the target closer and from overhead: use its fix.
                    t.east, t.north, t.alt = east, north, alt
                    note = (f"seen by confirmation drone's thermal camera ({det['detection_id']}), "
                            f"peak {det.get('peak_temperature_c')} C")
                    if not self.try_confirm(t, note):
                        self.publish(t, note + "; waiting for YOLO on the RGB photos")
                elif t is None:
                    self.get_logger().info(f"confirmation drone saw a heat source away from any "
                                           f"target ({det['detection_id']}); ignored")
                return

            if t is None:
                t = Target(self.next_num, east, north, alt, det)
                self.next_num += 1
                self.targets.append(t)
                self.publish(t, f"new target from {det['detection_id']} at E {east:.1f} N {north:.1f}")
                if self.stop_after > 0 and not self.recall and len(self.targets) >= self.stop_after:
                    self.recall = True
                    self.takeovers.clear()          # a takeover that has not started is no longer needed
                    self.fleet_event("search_recalled", target=t.id,
                                     reason=f"{len(self.targets)} of {self.stop_after} expected people found")
            elif det["detection_id"] not in t.reports:
                t.reports.append(det["detection_id"])
                t.drones.add(det["drone_id"])
                self.publish(t, f"also reported as {det['detection_id']} (merged)")

    # ------------------------------------------------------------------ RGB close-up

    def try_confirm(self, t, note):
        """Confirm t if the evidence is complete (call with self.lock held). Returns True if so."""
        if t.status != "confirming" or not t.thermal_seen:
            return False
        if self.person_det is not None and not any(v and v > 0 for v in t.yolo.values()):
            return False
        t.status = "confirmed"
        t.confirmed_at = utc_now()
        if self.person_det is not None:
            best = max((v for v in t.yolo.values() if v), default=0)
            note += f" (thermal + YOLO person {best:.2f})"
        self.publish(t, note)
        return True

    def manage_closeup_sub(self):
        """Runs in the executor thread: subscribe to the wanted RGB camera only while a photo is
        needed, so the lazy bridge does not make Gazebo render it the rest of the time."""
        want = self.want_closeup
        topic = f"/drone{self.confirm_drone}/{want[1]}_camera/image_raw" if want else None
        if self.closeup_sub is not None and topic != self.closeup_topic:
            self.destroy_subscription(self.closeup_sub)
            self.closeup_sub, self.closeup_topic = None, None
        if topic is not None and self.closeup_sub is None:
            self.closeup_sub = self.create_subscription(Image, topic, self.on_closeup, 10)
            self.closeup_topic = topic

    def on_closeup(self, msg):
        want = self.want_closeup
        if want is None or msg.encoding != "rgb8" or self.closeup_topic is None \
                or f"/{want[1]}_camera/" not in self.closeup_topic:
            return
        t, cam = want
        img = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step)[:, :msg.width * 3]
        name = f"closeup_{t.id}_drone{self.confirm_drone}.png" if cam == "down" \
            else f"closeup_face_{t.id}_drone{self.confirm_drone}.png"
        path = os.path.join(self.out_dir, name)
        rgb = np.ascontiguousarray(img.reshape(msg.height, msg.width, 3))
        PILImage.fromarray(rgb).save(path)
        self.want_closeup = None
        key = "above" if cam == "down" else "face"
        what = "RGB photo from above" if cam == "down" else "RGB face-to-face photo"
        yolo_note, boxes = "", None
        if self.person_det is not None:
            try:
                t0 = time.time()
                boxes = self.person_det.detect(rgb)
                ms = (time.time() - t0) * 1000
                from sar_person_rgb import annotate
                path = path[:-4] + "_yolo.png"
                annotate(rgb, boxes[:1]).save(path)
                yolo_note = (f"; YOLO: person {boxes[0][4]:.2f} ({ms:.0f} ms)" if boxes
                             else f"; YOLO: no person ({ms:.0f} ms)")
            except Exception as e:      # never lose the photo over the detector
                self.get_logger().error(f"YOLO failed on {name}: {e}")
                boxes = None
        with self.lock:
            if cam == "down":
                t.rgb_closeup = path
            else:
                t.rgb_face = path
            if boxes is not None:
                t.yolo[key] = round(boxes[0][4], 3) if boxes else 0.0
            note = f"{what} saved to {path}{yolo_note}"
            if not (boxes and self.try_confirm(t, note)):
                self.publish(t, note)

    def face_spot(self, e, n):
        """Where to take the face-to-face photo of a person at (e, n): returns
        (east, north, alt_amsl, heading_deg towards the person)."""
        ground = self.terrain.height_amsl(e, n)
        eye = ground + 1.5
        bearings = [self.face_bearing] if self.face_bearing >= 0 else [i * 22.5 for i in range(16)]
        best = None
        for b in bearings:
            se, sn = math.sin(math.radians(b)), math.cos(math.radians(b))
            # Clear the highest ground between the drone and the person (skip the last metre,
            # which is the person's own spot).
            top = max(self.terrain.height_amsl(e + se * d, n + sn * d)
                      for d in np.linspace(1.0, self.face_dist, 8))
            alt = top + self.face_agl
            score = abs(alt - eye)
            if best is None or score < best[0]:
                best = (score, e + se * self.face_dist, n + sn * self.face_dist, alt, (b + 180.0) % 360.0)
        return best[1:]

    # ------------------------------------------------------------------ sorties

    def sortie_loop(self):
        while rclpy.ok():
            with self.lock:
                todo = [t for t in self.targets if t.status == "unconfirmed"]
            if not todo:
                time.sleep(1.0)
                self.vehicle.recv(timeout=0.2)   # keep GCS heartbeat going
                continue
            try:
                self.fly_sortie(todo)
            except Exception as e:  # keep coordinating even if one sortie fails
                self.get_logger().error(f"sortie failed: {e}")
                time.sleep(5.0)

    def order_targets(self, todo, start=None):
        order, here = [], start or self.pad
        rest = list(todo)
        while rest:
            t = min(rest, key=lambda t: math.hypot(t.east - here[0], t.north - here[1]))
            order.append(t)
            rest.remove(t)
            here = (t.east, t.north)
        return order

    def sortie_items(self, start, order, takeoff):
        """Confirmation-drone mission: from `start` (the pad with a takeoff, or the drone's current
        position when re-planning in flight) over each target in `order` (descend, hover, climb
        back, via the face-to-face photo spot), then home and land. Returns (items,
        {target id: (descend seq, loiter seq, face seq, (face east, face north, heading))})."""
        corners = [start] + [(t.east, t.north) for t in order] + [self.pad]
        grad_up = 0.8 * self.climb / self.speed
        grad_down = 0.8 * self.descent / self.speed
        wps = plan_route(corners, self.terrain, self.transit_agl, grad_up, grad_down)

        def item_wp(e, n, alt, accept=3.0):
            lat, lon = self.geo.geo_from_enu(e, n)
            return dict(cmd=MAV.MAV_CMD_NAV_WAYPOINT, frame=MAV.MAV_FRAME_GLOBAL, p2=accept,
                        p4=float("nan"), x=int(lat * 1e7), y=int(lon * 1e7), z=alt)

        pad_lat, pad_lon = self.geo.geo_from_enu(*self.pad)
        items = []
        if takeoff:
            items.append(dict(cmd=MAV.MAV_CMD_NAV_TAKEOFF, frame=MAV.MAV_FRAME_GLOBAL, p4=float("nan"),
                              x=int(pad_lat * 1e7), y=int(pad_lon * 1e7), z=wps[0][2]))
        items.append(dict(cmd=MAV.MAV_CMD_DO_CHANGE_SPEED, frame=MAV.MAV_FRAME_MISSION, p1=1,
                          p2=self.speed, p3=-1))
        hover = {}   # target id -> (descend seq, loiter seq, face seq, face spot)
        pending = list(order)
        # From the pad the takeoff item covers wps[0]; in flight, first go to transit height here.
        for e, n, alt in (wps[1:-1] if takeoff else wps[:-1]):
            items.append(item_wp(e, n, alt))
            if pending and math.isclose(e, pending[0].east, abs_tol=1e-3) and \
                    math.isclose(n, pending[0].north, abs_tol=1e-3):
                t = pending.pop(0)
                low = self.terrain.height_amsl(e, n) + self.confirm_agl
                lat, lon = self.geo.geo_from_enu(e, n)
                items.append(item_wp(e, n, low, accept=1.0))
                descend_seq = len(items) - 1
                items.append(dict(cmd=MAV.MAV_CMD_NAV_LOITER_TIME, frame=MAV.MAV_FRAME_GLOBAL,
                                  p1=self.loiter_s, x=int(lat * 1e7), y=int(lon * 1e7), z=low))
                loiter_seq = len(items) - 1
                # Face to face: drop down beside the person, turn towards them and hold for the
                # front-camera photo (p1 = hold time, p4 = heading), then climb straight up.
                fe, fn, falt, heading = self.face_spot(e, n)
                flat, flon = self.geo.geo_from_enu(fe, fn)
                items.append(dict(cmd=MAV.MAV_CMD_NAV_WAYPOINT, frame=MAV.MAV_FRAME_GLOBAL,
                                  p1=self.face_hold, p2=1.0, p4=heading,
                                  x=int(flat * 1e7), y=int(flon * 1e7), z=falt))
                hover[t.id] = (descend_seq, loiter_seq, len(items) - 1, (fe, fn, heading))
                items.append(item_wp(fe, fn, alt))   # climb back to transit height
        items.append(item_wp(self.pad[0], self.pad[1], wps[-1][2]))
        items.append(dict(cmd=MAV.MAV_CMD_NAV_LAND, frame=MAV.MAV_FRAME_GLOBAL, p4=float("nan"),
                          x=int(pad_lat * 1e7), y=int(pad_lon * 1e7), z=0))
        return items, hover

    def fly_sortie(self, todo):
        order = self.order_targets(todo)
        items, hover = self.sortie_items(self.pad, order, takeoff=True)
        names = ", ".join(t.id for t in order)
        self.get_logger().info(f"launching confirmation drone to {names} ({len(items)} mission items)")
        # Right after a landing PX4 still treats the previous mission as finished; arming then makes
        # it report "Mission finished" and auto-disarm. Go to Hold first, upload, arm, and start the
        # mission explicitly from item 0.
        self.vehicle.command(MAV.MAV_CMD_DO_SET_MODE, MAV.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 4, 3)
        if not self.vehicle.upload(items):
            raise RuntimeError("mission upload rejected")
        if self.vehicle.command(MAV.MAV_CMD_DO_SET_MODE, MAV.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 4, 4) \
                != MAV.MAV_RESULT_ACCEPTED:
            raise RuntimeError("could not switch to mission mode")
        if self.vehicle.command(MAV.MAV_CMD_COMPONENT_ARM_DISARM, 1) != MAV.MAV_RESULT_ACCEPTED:
            raise RuntimeError("arming rejected")
        self.vehicle.command(MAV.MAV_CMD_MISSION_START, 0, len(items) - 1)

        by_id = {t.id: t for t in order}
        self.face_missed = set()
        current, was_armed, resync, last_replan = 0, False, False, 0.0
        while True:
            msg = self.vehicle.recv(["MISSION_CURRENT", "HEARTBEAT", "GLOBAL_POSITION_INT", "STATUSTEXT"])
            if msg is not None and msg.get_type() == "MISSION_CURRENT":
                # After an in-flight re-plan PX4 may still report the old mission's item for a
                # moment; wait until it reports the start of the new one.
                if not resync or msg.seq <= 1:
                    current, resync = msg.seq, False
            if resync:
                continue
            # People found while the drone is already flying join this trip instead of waiting
            # for it to land: re-plan from here, unless it is busy descending/hovering over one.
            busy = any(h[0] - 1 <= current <= h[2] + 1 for h in hover.values())
            with self.lock:
                new = [t for t in self.targets if t.status == "unconfirmed" and t.id not in by_id]
            if new and not busy and self.vehicle.armed and self.vehicle.pos is not None \
                    and time.time() - last_replan > 5.0:
                last_replan = time.time()
                left = [by_id[tid] for tid, h in hover.items() if h[0] > current]
                here = self.geo.enu_from_geo(self.vehicle.pos.lat * 1e-7, self.vehicle.pos.lon * 1e-7)
                order = self.order_targets(left + new, start=here)
                items, new_hover = self.sortie_items(here, order, takeoff=False)
                if self.vehicle.upload(items):
                    self.vehicle.command(MAV.MAV_CMD_DO_SET_MISSION_CURRENT, 0)
                    hover, current, resync = new_hover, 0, True
                    by_id.update({t.id: t for t in new})
                    names = ", ".join(sorted(by_id))
                    self.get_logger().info(
                        f"confirmation drone: added {', '.join(t.id for t in new)} to the current trip "
                        f"(still to visit: {', '.join(t.id for t in order)})")
                continue
            for tid, (d_seq, l_seq, f_seq, (fe, fn, heading)) in hover.items():
                t = by_id[tid]
                with self.lock:
                    if current == d_seq and t.status == "unconfirmed":
                        t.status = "confirming"
                        self.publish(t, "confirmation drone arriving overhead")
                    if current == l_seq and self.vehicle.pos is not None and not t.rgb_closeup \
                            and self.want_closeup is None:
                        self.want_closeup = (t, "down")
                    if current == f_seq and not t.rgb_face and self.want_closeup is None \
                            and self.facing(fe, fn, heading):
                        self.want_closeup = (t, "front")
                    if current > f_seq and not t.rgb_face and t.id not in self.face_missed:
                        self.face_missed.add(t.id)
                        self.get_logger().warn(f"{t.id}: left the face-to-face spot before the photo")
                    if current > l_seq and t.status == "confirming" and not t.thermal_seen:
                        t.status = "not_found"
                        self.publish(t, f"nothing seen during {self.loiter_s:.0f} s hover")
                    if current > f_seq + 1 and t.status == "confirming":
                        t.status = "thermal_only"
                        self.publish(t, "thermal camera saw it, but YOLO found no person in the RGB photos")
            if self.vehicle.armed:
                was_armed = True
            elif was_armed:
                break
        self.want_closeup = None
        self.get_logger().info(f"confirmation drone back on its pad after {names}")


    def facing(self, fe, fn, heading):
        """True once the confirmation drone is at the face-to-face spot and turned to the person."""
        pos = self.vehicle.pos
        if pos is None or pos.hdg == 65535:
            return False
        here = self.geo.enu_from_geo(pos.lat * 1e-7, pos.lon * 1e-7)
        yaw_err = abs((pos.hdg / 100.0 - heading + 180.0) % 360.0 - 180.0)
        return math.hypot(here[0] - fe, here[1] - fn) < 1.5 and yaw_err < 10.0

    # ------------------------------------------------------------------ backup drone

    def sim_now(self):
        """Simulation time in seconds (from /clock via use_sim_time), or None before /clock arrives."""
        t = self.get_clock().now().nanoseconds
        return t * 1e-9 if t > 0 else None

    def fleet_event(self, event, **fields):
        data = dict(event=event, utc=utc_now(), **fields)
        self.fleet_pub.publish(String(data=json.dumps(data)))
        self.get_logger().info(f"FLEET {event}: " + ", ".join(f"{k}={v}" for k, v in fields.items()))

    def send_home(self, v, pad, speed):
        """Replace a flying drone's mission with a terrain-following route from where it is to
        `pad` at the search height, then land there. Returns True if PX4 accepted it."""
        here = self.geo.enu_from_geo(v.pos.lat * 1e-7, v.pos.lon * 1e-7)
        route = plan_route([here, pad], self.terrain, self.search_agl,
                           0.8 * self.climb / speed, 0.8 * self.descent / speed)
        items = []
        for e, n, alt in route:
            lat, lon = self.geo.geo_from_enu(e, n)
            items.append(dict(cmd=MAV.MAV_CMD_NAV_WAYPOINT, frame=MAV.MAV_FRAME_GLOBAL, p2=3.0,
                              p4=float("nan"), x=int(lat * 1e7), y=int(lon * 1e7), z=alt))
        pad_lat, pad_lon = self.geo.geo_from_enu(*pad)
        items.append(dict(cmd=MAV.MAV_CMD_NAV_LAND, frame=MAV.MAV_FRAME_GLOBAL, p4=float("nan"),
                          x=int(pad_lat * 1e7), y=int(pad_lon * 1e7), z=0))
        if not v.upload(items):
            return False
        v.command(MAV.MAV_CMD_DO_SET_MISSION_CURRENT, 0)
        return True

    def plan_csv(self, drone, region):
        path = os.path.expanduser(f"~/sar_sim/missions/plan_drone{drone}_{region}_{int(self.search_agl)}m.csv")
        rows = []
        with open(path) as f:
            next(f)
            for line in f:
                e, n, a, _t = map(float, line.split(","))
                rows.append((e, n, a))
        return rows

    def watch_primary(self, drone, region):
        """Watch one search drone on its own MAVLink link; queue a takeover if it fails mid-search."""
        v = Vehicle(drone, 14620 + drone, 14630 + drone)
        # Heartbeat timeout is measured in SIMULATION time: PX4 sends heartbeats per sim second, so
        # when Gazebo stalls every drone goes quiet at once. Wall-clock timeouts gave false alarms.
        state, seq, last_hb, n_wps, pad, resting_since = "idle", 0, None, None, None, None
        self.get_logger().info(f"watching search drone {drone} ({region} half)")
        while rclpy.ok():
            msg = v.recv(["HEARTBEAT", "MISSION_CURRENT", "GLOBAL_POSITION_INT"], timeout=0.5)
            now = self.sim_now()
            if now is None:
                continue
            mode = None
            if msg is not None:
                t = msg.get_type()
                if t == "HEARTBEAT" and msg.get_srcComponent() == 1:
                    last_hb = now
                    mode = ((msg.custom_mode >> 16) & 0xFF, (msg.custom_mode >> 24) & 0xFF)
                elif t == "MISSION_CURRENT":
                    seq = msg.seq
            if state == "idle":
                if not v.armed and v.pos is not None:      # still on the pad: remember where it is
                    pad = self.geo.enu_from_geo(v.pos.lat * 1e-7, v.pos.lon * 1e-7)
                plan = self.plan_csv(drone, region) if v.armed and mode == (4, 4) else None
                # 2 <= seq < len(plan): right after arming PX4 can still report the last item of a
                # previous (finished) mission, which must not count as "search finished".
                if plan is not None and 2 <= seq < len(plan):
                    n_wps = len(plan)
                    if pad is None:                         # started mid-flight: plan starts at home
                        pad = plan[0][:2]
                    state = "searching"
                    self.fleet_event("search_started", drone=drone, region=region, waypoints=n_wps)
                continue
            if state == "recalled":
                if mode is not None and not v.armed:
                    state = "landed"
                    self.fleet_event("search_drone_landed", drone=drone, region=region)
                continue
            if state == "failed":
                # A failsafe landing on a steep slope can leave the drone resting on the ground with
                # its motors still running: PX4's land detector never triggers. If it sits still
                # within 1.5 m of the terrain for 5 s of sim time, disarm it (forced).
                if v.armed and v.pos is not None:
                    e, n = self.geo.enu_from_geo(v.pos.lat * 1e-7, v.pos.lon * 1e-7)
                    agl = v.pos.alt * 1e-3 - self.terrain.height_amsl(e, n)
                    still = abs(v.pos.vx) + abs(v.pos.vy) + abs(v.pos.vz) < 30      # cm/s
                    if agl < 1.5 and still:
                        resting_since = resting_since if resting_since is not None else now
                        if now - resting_since > 5.0:
                            v.command(MAV.MAV_CMD_COMPONENT_ARM_DISARM, 0, 21196)   # 21196: force
                            self.fleet_event("failed_drone_disarmed", drone=drone,
                                             note=f"resting {agl:.1f} m above ground, motors stopped")
                            resting_since = now + 1e9                               # once
                    else:
                        resting_since = None
                elif mode is not None and not v.armed and resting_since != -1:
                    resting_since = -1
                    self.fleet_event("failed_drone_landed", drone=drone, region=region)
                continue
            if state != "searching":
                continue
            if self.recall and pad is not None and v.pos is not None:
                state = "recalled"
                ok = self.send_home(v, pad, self.search_speed)
                self.fleet_event("search_drone_recalled", drone=drone, region=region, at_item=seq,
                                 note="flying home to land on its pad" if ok else "return upload FAILED")
                continue
            reason = None
            if seq >= n_wps:                       # flying the home waypoint / landing: search done
                state = "done"
                self.fleet_event("search_finished", drone=drone, region=region)
                continue
            if last_hb is not None and now - last_hb > self.hb_timeout:
                reason = f"no heartbeat for {self.hb_timeout:.0f} s of sim time (drone lost)"
            elif mode is not None and v.armed and mode != (4, 4):
                names = {(4, 5): "RTL", (4, 6): "LAND", (4, 3): "HOLD"}
                reason = f"left mission mode for {names.get(mode, mode)} (failsafe?)"
            elif mode is not None and not v.armed:
                reason = "disarmed before finishing the search"
            if reason:
                state = "failed"
                with self.lock:
                    self.failed_drones.add(drone)
                self.fleet_event("search_drone_failed", drone=drone, region=region, at_item=seq,
                                 reason=reason)
                with self.lock:
                    self.takeovers.append((drone, region, seq, reason))

    def backup_loop(self):
        while rclpy.ok():
            with self.lock:
                job = self.takeovers.pop(0) if self.takeovers else None
            if job is None:
                self.backup.recv(timeout=0.5)       # keep GCS heartbeat going while idle
                continue
            try:
                self.fly_takeover(*job)
            except Exception as e:
                self.get_logger().error(f"backup takeover failed: {e}")

    def fly_takeover(self, drone, region, seq, reason):
        if self.recall:
            self.fleet_event("takeover_skipped", failed_drone=drone, note="search already recalled")
            return
        wps = self.plan_csv(drone, region)
        # Mission item k (k >= 2) flies to wps[k - 1]; the last item reached was seq - 1 -> wps[seq - 2].
        start = max(1, seq - 2)
        remaining = wps[start:-1]                   # exclude the failed drone's own return-home point
        if not remaining:
            self.fleet_event("takeover_skipped", failed_drone=drone, note="nothing left to search")
            return
        grad_up = 0.8 * self.climb / self.search_speed
        grad_down = 0.8 * self.descent / self.search_speed
        pad = self.backup_pad
        r0, rN = remaining[0], remaining[-1]
        climb_grad = max(grad_up, math.tan(math.radians(self.backup_climb_deg)))
        out = plan_route([pad, r0[:2]], self.terrain, self.backup_transit_agl, climb_grad, grad_down)
        back = plan_route([rN[:2], pad], self.terrain, self.backup_transit_agl, climb_grad, grad_down)

        def wp(e, n, alt):
            lat, lon = self.geo.geo_from_enu(e, n)
            return dict(cmd=MAV.MAV_CMD_NAV_WAYPOINT, frame=MAV.MAV_FRAME_GLOBAL, p2=3.0,
                        p4=float("nan"), x=int(lat * 1e7), y=int(lon * 1e7), z=alt)

        pad_lat, pad_lon = self.geo.geo_from_enu(*pad)
        items = [dict(cmd=MAV.MAV_CMD_NAV_TAKEOFF, frame=MAV.MAV_FRAME_GLOBAL, p4=float("nan"),
                      x=int(pad_lat * 1e7), y=int(pad_lon * 1e7), z=out[0][2]),
                 dict(cmd=MAV.MAV_CMD_DO_CHANGE_SPEED, frame=MAV.MAV_FRAME_MISSION, p1=1,
                      p2=self.search_speed, p3=-1)]
        items += [wp(*w) for w in out[1:]]          # transit at backup_transit_agl, ends above r0
        items += [wp(*w) for w in remaining]        # descend at r0, then the remaining sweeps
        items += [wp(*w) for w in back]             # climb at the last sweep point, transit home
        items.append(dict(cmd=MAV.MAV_CMD_NAV_LAND, frame=MAV.MAV_FRAME_GLOBAL, p4=float("nan"),
                          x=int(pad_lat * 1e7), y=int(pad_lon * 1e7), z=0))

        self.fleet_event("takeover_started", backup_drone=self.backup_drone, failed_drone=drone,
                         region=region, resume_at=f"E {r0[0]:.0f} N {r0[1]:.0f}",
                         remaining_waypoints=len(remaining), reason=reason)
        v = self.backup
        v.command(MAV.MAV_CMD_DO_SET_MODE, MAV.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 4, 3)
        if not v.upload(items):
            raise RuntimeError("backup mission upload rejected")
        if v.command(MAV.MAV_CMD_DO_SET_MODE, MAV.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 4, 4) \
                != MAV.MAV_RESULT_ACCEPTED:
            raise RuntimeError("backup could not switch to mission mode")
        if v.command(MAV.MAV_CMD_COMPONENT_ARM_DISARM, 1) != MAV.MAV_RESULT_ACCEPTED:
            raise RuntimeError("backup arming rejected")
        v.command(MAV.MAV_CMD_MISSION_START, 0, len(items) - 1)

        was_armed, last_note, recalled = False, 0.0, False
        while True:
            msg = v.recv(["MISSION_CURRENT", "HEARTBEAT", "GLOBAL_POSITION_INT", "STATUSTEXT"])
            if self.recall and not recalled and v.armed and v.pos is not None:
                recalled = True
                ok = self.send_home(v, self.backup_pad, self.search_speed)
                self.fleet_event("backup_recalled", backup_drone=self.backup_drone, failed_drone=drone,
                                 note="flying home to land on its pad" if ok else "return upload FAILED")
            if msg is not None and msg.get_type() == "MISSION_CURRENT" and time.time() - last_note > 60:
                last_note = time.time()
                self.get_logger().info(f"backup drone {self.backup_drone}: item {msg.seq}/{len(items) - 1}")
            if v.armed:
                was_armed = True
            elif was_armed:
                break
        self.fleet_event("takeover_finished", backup_drone=self.backup_drone, failed_drone=drone,
                         region=region)


def main():
    rclpy.init()
    node = Coordinator()     # started with use_sim_time (see __init__)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
