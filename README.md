# Autonomous Multi-UAV Search and Rescue Simulation

Four simulated PX4 X500 drones take off from one launch site, search a mountain area for a
missing person, detect body heat with thermal cameras, confirm the find with a dedicated drone
(a thermal photo plus RGB photos from above and face to face, checked by the team's YOLOv8n person
model), and replace a search drone whose battery fails, all autonomously.

**Demo video:** https://youtu.be/S5LVrBllNOo  ·  **Poster and presentation:** [`docs/`](docs/)

Built with PX4 SITL, Gazebo Harmonic, ROS 2 Humble and Python, on Ubuntu 22.04.

| Drone | Role | Launch pad (world x east, y north) |
|---|---|---|
| 0 | Search drone, west half | blue, (-4, -4) |
| 1 | Search drone, east half | red, (4, -4) |
| 2 | Backup: takes over a failed search drone's remaining area | green, (-4, 4) |
| 3 | Confirmation: flies to each detection and confirms it | orange, (4, 4) |

**What works (tested in simulation):**
- One command starts everything; both search drones take off together (`run_mission.sh`).
- Terrain-following lawnmower search, 20 m above ground at 10 m/s (about 5 minutes for a
  120 m-radius area).
- Thermal person detection that reports the *person's* GPS position (0.5–2.4 m error in tests).
- Automatic confirmation flight with an RGB close-up; people found while drone 3 is flying are
  added to its current trip.
- The search stops when the expected number of people is found: all drones fly home and land.
- Backup takeover after a search drone fails (battery failsafe, failsafe landing or lost link),
  resuming from the last waypoint the failed drone reached.
- Live web dashboard: positions of all drones, key moments with the thermal detection and the RGB
  close-up, events; can be recorded to video.

---

## Contents

1. [Install on a new PC (step by step)](#1-install-on-a-new-pc-step-by-step)
2. [Run the simulation](#2-run-the-simulation)
3. [How it works](#3-how-it-works)
4. [Repository layout](#4-repository-layout)
5. [Troubleshooting](#5-troubleshooting)
6. [Known limitations](#6-known-limitations)
7. [Credits](#7-credits)

---

## 1. Install on a new PC (step by step)

Do the steps in order. Each step ends with a **Check**: don't continue until the check passes.
Total time is about 2–3 hours, mostly downloads and the first PX4 build.

This guide uses **Windows + VMware Workstation** with an **Ubuntu 22.04** virtual machine.
ROS 2 Humble requires Ubuntu 22.04.

> **Performance in a VM.** A VMware VM can't use the PC's GPU for Gazebo's camera sensors, so
> they are rendered on the CPU. The more CPU cores and RAM you give the VM, the faster the
> simulation runs. `start_drones.sh` detects the VM and switches to software rendering by
> itself. In tests it was much faster than VMware's 3D driver for the cameras.

### Step 0a: Create the virtual machine

1. Install **VMware Workstation Pro** on Windows (free for personal use) from
   https://www.vmware.com/products/desktop-hypervisor/workstation-and-fusion
2. Download the **Ubuntu 22.04 LTS Desktop** ISO (`ubuntu-22.04.x-desktop-amd64.iso`) from
   https://releases.ubuntu.com/22.04/
3. In VMware: **File → New Virtual Machine → Typical**. Select the Ubuntu ISO and follow the
   wizard. Name the VM, for example `SAR-Ubuntu22`.
4. Before the first start, open **Edit virtual machine settings** and set:

| Setting | Value |
|---|---|
| **Processors** | 1 processor, **as many cores as possible, leaving 2 for Windows** (for example 10 of 12, or 14 of 16) |
| **Memory** | **at least 16 GB**, about half to two-thirds of the PC's RAM (4 drones need about 8 GB) |
| **Hard disk** | **100 GB**, "Store virtual disk as a single file" |
| **Display** | "Accelerate 3D graphics" **on**, graphics memory as high as allowed (makes the Gazebo window smoother) |
| **Network** | NAT (default) |

**Check:** the VM settings show your core count and memory.

### Step 0b: Install Ubuntu in the VM

1. Start the VM and choose **Install Ubuntu**.
2. Choose **Normal installation** and tick **Download updates while installing**.
3. Choose **Erase disk and install Ubuntu**. This only erases the VM's virtual disk, not Windows.
4. Create your user. With username `twx`, the paths in this guide match exactly; any username
   works, because the scripts use `$HOME`.
5. Restart when asked, then log in.

**Check:** in a terminal (`Ctrl+Alt+T`), `lsb_release -ds` prints `Ubuntu 22.04.x LTS`.

### Step 0c: VMware tools, updates, and the Xorg desktop session

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y open-vm-tools open-vm-tools-desktop
sudo reboot
```

`open-vm-tools-desktop` gives copy/paste between Windows and the VM and resizes the screen
with the window.

Then use the **Xorg** session, because the Gazebo window has problems on Wayland:

1. Log out.
2. On the login screen, click your name, then the **gear icon** at the bottom right.
3. Choose **Ubuntu on Xorg**, and log in.

**Check:** `echo $XDG_SESSION_TYPE` prints `x11`, and `nproc` prints the number of cores you
gave the VM.

### Step 1: Basic tools

```bash
sudo apt update
sudo apt install -y git curl wget python3-pip
```

**Check:** `git --version` prints a version.

### Step 2: PX4-Autopilot (also installs Gazebo Harmonic)

This project was developed and tested with PX4 commit `c4b8f107ae` (2026-11-15). Use the
same commit so the simulation behaves the same way.

```bash
cd ~
git clone https://github.com/PX4/PX4-Autopilot.git --recursive
cd ~/PX4-Autopilot
git checkout c4b8f107ae
git submodule update --init --recursive
bash ./Tools/setup/ubuntu.sh
```

`ubuntu.sh` installs the build tools, PX4's Python packages and **Gazebo Harmonic**. It asks
for your password and takes 10–30 minutes. **Reboot when it finishes:**

```bash
sudo reboot
```

**Check:** `gz sim --versions` prints a version starting with `8.`.

### Step 3: Build PX4 and test one drone

```bash
cd ~/PX4-Autopilot
make px4_sitl gz_x500
```

The first build takes 5–15 minutes. A Gazebo window opens with a drone on a grey ground plane,
and the terminal shows a `pxh>` prompt.

If the Gazebo window stays black, flickers, or Gazebo crashes (common with VMware's 3D driver),
press `Ctrl+C` and start it with software rendering instead:

```bash
LIBGL_ALWAYS_SOFTWARE=1 make px4_sitl gz_x500
```

**Check:** type `commander takeoff` at the `pxh>` prompt. The drone takes off in Gazebo.
Then press `Ctrl+C` to stop.

### Step 4: ROS 2 Humble

These are the official steps from the ROS 2 Humble documentation
(https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html). If a command fails,
follow that page instead.

```bash
# Locale with UTF-8
sudo apt update && sudo apt install -y locales
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
export LANG=en_US.UTF-8

# Enable the Ubuntu "universe" repository
sudo apt install -y software-properties-common
sudo add-apt-repository -y universe

# Add the ROS 2 package source
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F\" '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo $VERSION_CODENAME)_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb

# Install ROS 2 Humble
sudo apt update
sudo apt upgrade -y
sudo apt install -y ros-humble-desktop

# Load ROS 2 automatically in every new terminal
echo "source /opt/ros/humble/setup.bash" >> ~/.bashrc
source ~/.bashrc
```

**Check:** in a **new** terminal, `ros2 --help` prints the ROS 2 command list.

### Step 5: ROS 2 ↔ Gazebo Harmonic bridge

ROS 2 Humble's default bridge is built for an older Gazebo. The Harmonic version comes from
the Gazebo package source that `ubuntu.sh` added in Step 2:

```bash
sudo apt install -y ros-humble-ros-gzharmonic
```

**Check:** `ros2 pkg list | grep ros_gz_bridge` prints `ros_gz_bridge`.

### Step 6: Python packages for the project

```bash
sudo apt install -y python3-numpy python3-pil python3-matplotlib
pip3 install --user pymavlink
# Optional, for the videos (map video and dashboard recording) when ffmpeg isn't installed:
pip3 install --user imageio-ffmpeg
```

The dashboard recorder also uses Firefox's `geckodriver`, which comes with the Ubuntu Firefox
snap (`geckodriver --version` to check).

**Check:**

```bash
python3 -c "import pymavlink, numpy, PIL; print('python OK, numpy', numpy.__version__)"
```

It should print `python OK`. NumPy must be **1.x** (Ubuntu 22.04 ships 1.21). If it prints
2.x, see [Troubleshooting](#5-troubleshooting).

**YOLO person check (recommended):** the confirmation drone runs the team's YOLOv8n person
model on its RGB photos. Convert the model to ONNX once (about 1 GB of downloads, into a
separate environment `~/sar_sim/.venv-yolo`, so ROS's Python is not touched):

```bash
~/sar_sim/yolo_model/export_onnx.sh      # weights/best.pt -> weights/best.onnx, + onnxruntime
```

Without it the coordinator logs `RGB person check off` and confirms on the thermal camera alone.

### Step 7: Get this project and link it into PX4

The repository is public, so cloning over HTTPS needs no SSH key or GitHub login:

```bash
cd ~
git clone https://github.com/twx1-KSA/sar_sim.git sar_sim
cd ~/sar_sim
git config user.name "TWX"
git config user.email "260037218+twx1-KSA@users.noreply.github.com"
./install.sh
```

`install.sh` links the SAR world and models into `~/PX4-Autopilot/Tools/simulation/gz`, where
PX4 and Gazebo look for them. It uses links, not copies, so edits in `~/sar_sim` take effect
immediately. If PX4 is not in `~/PX4-Autopilot`, run `PX4_DIR=/path/to/PX4-Autopilot ./install.sh`.

Optional: `./install.sh --extras` also installs the earlier `x500_360_cam` experiment
(airframe 4022). After that, run `make px4_sitl` again in `~/PX4-Autopilot`.

**Check:** `ls -l ~/PX4-Autopilot/Tools/simulation/gz/worlds/sar_mountain.sdf` shows an arrow
(`->`) pointing to `~/sar_sim/gz/worlds/sar_mountain.sdf`.

**Optional: push changes from this PC.** Cloning and pulling work without a login, but pushing
needs an SSH key on your GitHub account:

```bash
ssh-keygen -t ed25519 -C "TWX sar_sim $(hostname)" -f ~/.ssh/id_ed25519 -N ""
cat ~/.ssh/id_ed25519.pub
```

Open https://github.com/settings/ssh/new, enter a title (for example `New PC`), paste the line
printed by `cat`, and click **Add SSH key**. Then switch the clone to SSH:

```bash
cd ~/sar_sim
git remote set-url origin git@github.com:twx1-KSA/sar_sim.git
```

**Check:** `ssh -T git@github.com` answers `Hi twx1-KSA! You've successfully authenticated`.
Type `yes` if it asks whether to trust github.com.

### Step 8: First SAR test, one drone

```bash
GUI=1 ~/sar_sim/start_drones.sh 0
```

A Gazebo window opens with the mountain terrain. The script prints a line like
`drone 0: [-4.00 -4.00 23.87] [-0.000 0.000 -0.000]`: the drone stands level on its blue
launch pad.

In a **second terminal**:

```bash
ros2 launch ~/sar_sim/ros2/sar_bringup.launch.py drones:=0
```

In a **third terminal**:

```bash
ros2 topic list | grep drone0
```

**Check:** you see `/drone0/front_camera/image_raw`, `/drone0/down_camera/image_raw` and
`/drone0/thermal_camera/image_raw`. To look at them: `ros2 run rqt_image_view rqt_image_view`.

Stop everything:

```bash
~/sar_sim/stop_all.sh
```

### Step 9 (optional): QGroundControl

Download `QGroundControl-x86_64.AppImage` from https://docs.qgroundcontrol.com
(Download and Install, Ubuntu Linux), then:

```bash
sudo usermod -aG dialout $USER     # log out and back in after this
chmod +x ~/Downloads/QGroundControl-x86_64.AppImage
~/Downloads/QGroundControl-x86_64.AppImage
```

QGroundControl connects to the simulated drones automatically on UDP port 14550.

The installation is complete. Continue with [Run the simulation](#2-run-the-simulation).

---

## 2. Run the simulation

### The whole mission with one command

```bash
~/sar_sim/run_mission.sh                    # search; stop and fly home when 1 person is found
~/sar_sim/run_mission.sh --battery-fail     # + search drone 0's battery fails mid-search
~/sar_sim/run_mission.sh --people 0         # search the whole area, whatever is found
GUI=1 ~/sar_sim/run_mission.sh              # also open the Gazebo window (slower in a VM)
```

Then open the **live dashboard** at http://localhost:8080 (Firefox).

`run_mission.sh` moves the previous run's logs and photos to `~/sar_sim/runs/<date_time>/`,
then starts, in order: the dashboard, Gazebo with the 4 PX4 drones, the camera bridge and
4 thermal detectors, the coordinator, and finally **both search drones at the same time**. It
prints the key events and returns when the confirmation drone is home. The simulation keeps
running until `~/sar_sim/stop_all.sh` (or Ctrl+C in the launcher).

What you should see (search with `--battery-fail`):

1. Drones 0 and 1 take off together from the launch site and sweep the west and east halves.
2. At mission item 6, drone 0's battery drains; PX4 reports `Low battery`, its failsafe holds
   and lands the drone where it is.
3. The coordinator prints `FLEET search_drone_failed` and `FLEET takeover_started`: drone 2 flies
   to the last waypoint drone 0 reached and continues its sweeps.
4. A search drone detects body heat: `NEW detection D2-001 ...`, `T1 UNCONFIRMED`. The dashboard
   shows the thermal snapshot under **Key moments**.
5. With `--people 1` (default) the search stops: `FLEET search_recalled`; the search drones fly
   home and land on their pads.
6. Drone 3 flies to the person, descends to 10 m and hovers: `T1 CONFIRMED`, and its RGB
   close-up appears on the dashboard. It flies back and lands.

The 120 m search takes about 5 minutes of flying (each search drone flies ~0.9 km); in a VM,
which runs the simulation at about 0.3x real time, a full run takes 15–20 minutes.

**Success** means: the person is detected by a search drone, confirmed by drone 3 within a few
metres of the true position, and every drone except a failed one is back on its pad.

### Live dashboard and videos

```bash
python3 ~/sar_sim/dashboard/sar_dashboard.py           # started by run_mission.sh; port 8080
python3 ~/sar_sim/tools/record_dashboard.py --speed 4  # record the dashboard (headless Firefox), Ctrl+C to stop
python3 ~/sar_sim/tools/make_mission_video.py --agl 20 --radius 120 --photos ~/sar_sim/detections \
    --out ~/sar_sim/missions/mission.mp4               # top-down map video of the latest run, with photos
```

The dashboard shows the terrain map with every drone's position, heading and flight path;
each drone's live coordinates (east/north, latitude/longitude, altitude, speed); the
**confirmation photos** for each person (drone 3's thermal frame, the RGB photo from above and the
RGB face-to-face photo, each with its YOLO result); the **key moments** (heat detections,
confirmation, RGB photos), shown one at a time for at least 8 s each; targets; and the event
log. A new simulation run clears the old flight paths automatically.

### Confirmation drone and YOLO

For each target, drone 3 descends to 10 m above it and hovers (down-camera RGB photo), then
drops to 3 m above the ground 7 m beside the person, turns to face them and holds 6 s
(front-camera RGB photo), then climbs back. Both photos go through the team's YOLOv8n person
model (`yolo_model/`, 800 simulator images, precision 99.9 %, recall 100 %, mAP50-95 79.9 %);
the saved `*_yolo.png` photos show the box and confidence. A target is **confirmed** when drone
3's thermal camera sees it and YOLO finds a person in one of the photos; thermal without a YOLO
person ends as **thermal_only**. Coordinator parameters: `face_dist_m`, `face_agl`,
`face_hold_s`, `face_bearing_deg` (-1 = automatic side), `yolo_check`, `yolo_conf` (0.35),
`yolo_model`. The model was trained on simulator images only and does not generalise well to
real photos.

### Manual start (one terminal per step)

```bash
# Terminal 1: Gazebo + 4 PX4 drones on the launch site (add GUI=1 in front for the Gazebo window)
~/sar_sim/start_drones.sh

# Terminal 2: camera bridge + one thermal detector per drone
ros2 launch ~/sar_sim/ros2/sar_bringup.launch.py drones:=0,1,2,3

# Terminal 3: coordinator; stop the search when 1 person is found
cd ~/sar_sim/ros2 && python3 sar_coordinator.py --ros-args -p search_agl:=20.0 \
    -p search_speed:=10.0 -p transit_agl:=35.0 -p speed:=10.0 -p loiter_s:=10.0 -p stop_after_targets:=1

# Terminal 4 (optional): battery failure of drone 0 at mission item 6
~/sar_sim/scenario_battery_fail.sh 0 6

# Terminal 5: both search drones
cd ~/sar_sim/ros2
python3 sar_mission.py --drone 0 --region west --radius 120 --agl 20 --spacing 36 --speed 10 &
python3 sar_mission.py --drone 1 --region east --radius 120 --agl 20 --spacing 36 --speed 10
```

Without the extra options, `sar_mission.py` and the coordinator use the original 250 m search
at 12 m above ground and 5 m/s (about 17 minutes of flying per drone).

Watch the results live:

```bash
ros2 topic echo --full-length /sar/detections   # every detection
ros2 topic echo --full-length /sar/targets      # target status: unconfirmed / confirming / confirmed / not_found
ros2 topic echo --full-length /sar/fleet        # search started/finished, drone failed, backup takeover
```

Stop everything: `~/sar_sim/stop_all.sh`

### Test the backup drone

`run_mission.sh --battery-fail` (or `scenario_battery_fail.sh DRONE ITEM`) makes PX4's simulated
battery of one search drone drain to empty when it reaches the given mission item; PX4's real
low-battery failsafe then lands it. The script resets the battery parameters to PX4's defaults
and saves them when the drone has landed (PX4 SITL keeps parameters between runs).

A quicker manual test: force an emergency landing, as a PX4 failsafe would:

```bash
~/PX4-Autopilot/build/px4_sitl_default/bin/px4-commander --instance 0 mode auto:land
```

Within a few seconds the coordinator prints `FLEET search_drone_failed` and
`FLEET takeover_started`. Drone 2 then takes off and finishes drone 0's remaining sweeps.

Do **not** simulate a failure by killing a PX4 process. The drone's motors keep spinning, it
tumbles, and Gazebo crashes.

### Smaller runs

```bash
~/sar_sim/start_drones.sh 0                     # one drone only
ros2 launch ~/sar_sim/ros2/sar_bringup.launch.py drones:=0
cd ~/sar_sim/ros2 && python3 sar_mission.py --drone 0 --region west

python3 sar_mission.py --plan-only              # plan the search and save a map, without flying
python3 sar_mission.py --help                   # all options (height, spacing, speed, ...)
```

### Output files (not stored in git)

| Folder | Contents |
|---|---|
| `~/sar_sim/missions/` | search plan maps (`plan_*.png`), waypoints (`plan_*.csv`), flight logs (`flight_*.csv`), videos |
| `~/sar_sim/detections/` | thermal image for each detection (`det_*.png`), RGB close-up for each confirmed target (`closeup_*.png`) |
| `~/sar_sim/logs/` | logs of the current run: PX4 per drone, coordinator, detectors, missions, `positions.csv` (all drones) |
| `~/sar_sim/runs/` | earlier runs' logs and photos, moved here by `run_mission.sh` |

---

## 3. How it works

```
Gazebo Harmonic (world, physics, cameras)
   │ camera images                       ▲ motor commands
   ▼                                     │
ros_gz_bridge ──► ROS 2 topics       PX4 SITL x4 (flight control)
                     │                   ▲ missions, mode, arm (MAVLink)
                     ▼                   │
           thermal_detector x4 ──► /sar/detections ──► sar_coordinator ──► /sar/targets, /sar/fleet
                     ▲ drone position/attitude (MAVLink)       │
                     └─────────────── PX4 ◄───────────────────┘
           sar_mission.py (one per search drone) ──► PX4 mission upload
```

**World.** `gz/worlds/sar_mountain.sdf` holds a 500 × 500 m heightmap terrain up to 90 m high,
GPS origin 24.7136 N, 46.6753 E, 600 m AMSL. It contains one hidden person (a warm thermal
model, 99 m from the launch site; a second one is commented out) and the launch site: four
3 × 3 m pads 8 m apart around the centre, each levelled on the slope. The world lists all
Gazebo systems PX4 needs itself, because declaring any plugin in a world makes Gazebo ignore
PX4's `server.config`.

**Drone.** `gz/models/x500_dual_cam` is the PX4 X500 with three cameras:
- front RGB: 1280×960,
- downward RGB: 1280×960,
- downward thermal: 320×240, 0.01 K per count.

**Search (`ros2/sar_mission.py`).**
- Plans north-south sweep lines over one half of the circle (36 m apart at 20 m above ground,
  where the thermal camera sees about 47 m wide; 22 m apart at the default 12 m).
- Sets every waypoint to terrain height plus the search height, using the terrain heightmap.
- Shapes the altitude profile so the drone never has to climb or descend faster than 80% of
  PX4's limits.
- Uploads the plan as a normal PX4 mission over its own MAVLink link, arms and starts it from
  item 0 (PX4 SITL keeps the last mission, and would otherwise treat an identical, already
  flown plan as finished), and logs the clearance above ground.

**Detection (`ros2/thermal_detector.py`).**
1. Finds pixels above 300 K and groups them into blobs.
2. Casts a ray from the drone through each blob, using camera geometry and drone attitude, and
   intersects it with the terrain to get the person's GPS position.
3. Reports a detection once the person is seen in 3 frames.

**Coordinator (`ros2/sar_coordinator.py`).**
- **Targets:** merges sightings within 10 m into one target (T1, T2, ...). Sightings from a
  search drone that has failed are ignored: during its failsafe descent it is low, tilted and
  braking, and its sightings were projected 15–45 m away from the person.
- **Confirmation:** launches drone 3 about a second after a new target appears. It flies at
  `transit_agl` (35 m) above ground, descends to 10 m and hovers `loiter_s`. The target is
  confirmed when drone 3's own detector sees it, and an RGB close-up is saved. If another person
  is found while drone 3 is flying, its route is re-planned in the air to include them.
- **Stop when found:** with `stop_after_targets` = N, the N-th target ends the search: every
  searching drone, and the backup, gets a terrain-following route home and lands on its pad.
- **Backup:** watches drones 0 and 1. If one stops sending heartbeats for 5 s of simulation
  time, leaves mission mode (failsafe) or disarms early, drone 2 takes off immediately and
  resumes the plan from the last waypoint the failed drone reached. It transits at
  `backup_transit_agl` (28 m), between the search (20 m) and confirmation (35 m) heights, and
  may climb at up to `backup_climb_deg` (30°) while flying, so it leaves the pad sooner.

**Dashboard (`dashboard/sar_dashboard.py`).** Subscribes to Gazebo's pose stream (gz-transport
Python bindings) and to `/sar/fleet`, `/sar/targets` and `/sar/detections`, and serves a web page
that updates 5 times a second (Server-Sent Events). `--record FILE` writes every drone's
position to CSV for the map video.

**MAVLink ports per drone N** (PX4 instance N, system ID N+1):

| Port | Used by |
|---|---|
| 14550 | QGroundControl (all drones) |
| 14540+N | thermal detector N |
| 14600+N / 14610+N | `sar_mission.py`, or the coordinator for drones 2 and 3 |
| 14620+N / 14630+N | coordinator fleet monitor for search drones |

---

## 4. Repository layout

```
sar_sim/
├── README.md
├── install.sh              link world + models into PX4 (run once per PX4 checkout)
├── run_mission.sh          the whole mission with one command (+ --battery-fail)
├── start_drones.sh         start Gazebo + PX4 drones on the launch site
├── scenario_battery_fail.sh  make a search drone's battery fail at a given mission item
├── stop_all.sh             stop everything
├── dashboard/
│   ├── sar_dashboard.py    live dashboard server (http://localhost:8080)
│   └── index.html          dashboard page
├── tools/
│   ├── record_dashboard.py record the dashboard to MP4 (headless Firefox)
│   └── make_mission_video.py  top-down map video of a run, with the detection photos
├── gz/
│   ├── worlds/sar_mountain.sdf
│   └── models/
│       ├── sar_terrain/        heightmap terrain
│       ├── sar_person/         missing-person model with body heat
│       ├── x500_dual_cam/      drone with three cameras
│       ├── mono_cam_front/  mono_cam_down/  thermal_cam_down/
├── ros2/
│   ├── sar_bringup.launch.py   camera bridge + detectors
│   ├── camera_bridge.launch.py
│   ├── thermal_detector.py
│   ├── sar_mission.py
│   ├── sar_coordinator.py
│   └── sar_geo.py              shared GPS / terrain helpers
└── extras/                 earlier x500_360_cam experiment (airframe 4022), not used by SAR
```

---

## 5. Troubleshooting

| Problem | Fix |
|---|---|
| `Unable to find uri[model://sar_terrain]` | Run `./install.sh`. When running `gz sim` by hand, first `source ~/PX4-Autopilot/build/px4_sitl_default/gz_env.sh`. |
| A drone is tilted or upside down on its pad (`Preflight Fail: Attitude failure`) | Only spawn drones at the positions in `start_drones.sh`. Other spots on the terrain can tip the drone over. |
| `ImportError: numpy.core.multiarray failed to import`, or cv2 errors | A pip-installed NumPy 2.x is hiding Ubuntu's NumPy 1.x. Run `pip3 install --user "numpy<2"`. |
| `ModuleNotFoundError: pymavlink` | `pip3 install --user pymavlink`. Don't run the scripts with `python3 -I`. |
| Camera topics exist but no images arrive | Image topics are lazy: they only render while something subscribes. For the 1280×960 RGB topics use reliable QoS (best-effort drops large frames). |
| Simulation slower than real time | Give the VM more CPU cores and RAM (VM settings, with the VM shut down). Run fewer drones (`start_drones.sh 0 1`). Close other programs on Windows. To compare, try VMware's 3D driver once with `SOFTWARE_GL=0 ~/sar_sim/start_drones.sh` and keep whichever is faster. |
| Gazebo window black, flickering or crashing in the VM | Use the Xorg session (Step 0c). Open the window with software rendering: `env -u WAYLAND_DISPLAY LIBGL_ALWAYS_SOFTWARE=1 gz sim -g` (attaches to an already running simulation), or start the drones with `GUI=1 ~/sar_sim/start_drones.sh`. |
| Copy/paste between Windows and the VM doesn't work | `sudo apt install -y open-vm-tools-desktop` and reboot the VM. |
| `gz sim` keeps running after `Ctrl+C` | `~/sar_sim/stop_all.sh` (it force-stops stuck processes). |
| Arming refused: `No connection to the GCS` | Normal without QGroundControl. The SAR scripts identify themselves as a GCS. |
| A drone arms and immediately reports `Mission finished, landed` | PX4 SITL kept the previous, identical mission as finished. Fixed in `sar_mission.py` (starts from item 0); for your own scripts send `MAV_CMD_MISSION_START` after arming. |
| `Low battery` / failsafe right after takeoff | A battery-failure run was interrupted and PX4 kept the failure parameters. Run `~/PX4-Autopilot/build/px4_sitl_default/bin/px4-param --instance 0 reset SIM_BAT_MIN_PCT SIM_BAT_DRAIN COM_LOW_BAT_ACT` and `... --instance 0 save`. |
| Screen recordings are black | Ubuntu's Wayland session blocks screen capture. Record the dashboard with `tools/record_dashboard.py` (headless Firefox), or use GNOME's recorder (Ctrl+Alt+Shift+R). |
| Dashboard: `Address already in use` | A dashboard is already running: `~/sar_sim/stop_all.sh`, or start it with `--port 8081`. |

---

## 6. Known limitations

- **Thermal-only detection:** anything warmer than 27 °C counts as a person. There's no RGB or
  YOLO check yet.
- **Slow flying:** the drones average about 3 m/s instead of the planned 5 m/s, because PX4 slows
  at every terrain-following waypoint. After peaks they stay high, because PX4's descent limit
  is 1.5 m/s.
- **Separation by route only:** drones are kept apart by their routes and transit heights
  (search 20 m, backup 28 m, confirmation 35 m). There is no active collision avoidance; at the
  shared launch site, drones taking off and landing can pass within about 6–8 m sideways.
- **Battery:** PX4's simulated battery is used only for the failure scenario. PX4's built-in
  return-to-home flies straight at 30 m above home, which is not safe over these peaks, so
  recalled drones use the coordinator's terrain-following route instead.
- **Detection position from a tilted drone:** sightings during hard manoeuvres are projected
  inaccurately; the coordinator ignores failed drones, but not other manoeuvres yet.
- **No QGroundControl alerts:** detections and targets go to ROS 2 topics only. QGroundControl
  does not show them yet.

---

## 7. Credits

- Missing-person mesh and textures: "Rescue Randy" by Open Robotics (Ian Chen, Cole Biesemeyer),
  from Gazebo Fuel: https://app.gazebosim.org/OpenRobotics/fuel/models/Rescue%20Randy.
  Check that page for its license before publishing this repository publicly.
- Drone, sensors and simulation integration: PX4-Autopilot (https://px4.io), BSD-3-Clause.
