#!/usr/bin/env bash
# Run the whole SAR mission with one command: simulation, ROS 2 nodes, coordinator, live dashboard
# and both search drones, which take off together.
#
#   ~/sar_sim/run_mission.sh                    # 5-min search (120 m radius), stop when 1 person found
#   ~/sar_sim/run_mission.sh --battery-fail     # + search drone 0's battery fails at mission item 6
#   ~/sar_sim/run_mission.sh --people 2         # stop after 2 people (or 0: search the whole area)
#   GUI=1 ~/sar_sim/run_mission.sh              # also open the Gazebo window (slower in a VM)
#
# Watch it at http://localhost:8080 (dashboard). Logs: ~/sar_sim/logs/. Photos: ~/sar_sim/detections/.
# The previous run's logs and photos are moved to ~/sar_sim/runs/<date_time>/ first.
# Ctrl+C or ~/sar_sim/stop_all.sh stops everything.

set -e
SAR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RADIUS=120 AGL=20 SPACING=36 SPEED=10 PEOPLE=1 BATTERY=0
while [ $# -gt 0 ]; do
    case "$1" in
        --battery-fail) BATTERY=1 ;;
        --people) PEOPLE="$2"; shift ;;
        --radius) RADIUS="$2"; shift ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) echo "unknown option $1 (see --help)"; exit 1 ;;
    esac
    shift
done

L="$SAR/logs"
source /opt/ros/humble/setup.bash
cd "$SAR"

"$SAR/stop_all.sh" >/dev/null 2>&1 || true

# Keep the previous run: move its logs and photos out of the way.
shopt -s nullglob
OLD=("$L"/*.log "$L"/*.csv "$SAR"/detections/*.png)
shopt -u nullglob
if [ ${#OLD[@]} -gt 0 ]; then
    ARCHIVE="$SAR/runs/$(date -r "${OLD[0]}" +%Y%m%d_%H%M%S)"
    mkdir -p "$ARCHIVE"
    mv "${OLD[@]}" "$ARCHIVE"/
    echo "previous run archived in $ARCHIVE"
fi
mkdir -p "$L" "$SAR/detections"

step() { echo "$(date +%T)  $*"; }
wait_for() {  # wait_for <file> <pattern> <count> <timeout_s> <what>
    local t=0
    until [ "$(grep -c "$2" "$1" 2>/dev/null)" -ge "$3" ]; do
        sleep 1; t=$((t + 1))
        if [ $t -ge "$4" ]; then echo "ERROR: timed out waiting for $5 (see $1)"; exit 1; fi
    done
    return 0
}

trap '"$SAR/stop_all.sh"; exit 0' INT

step "starting the dashboard: http://localhost:8080"
python3 "$SAR/dashboard/sar_dashboard.py" --record "$L/positions.csv" > "$L/dashboard.log" 2>&1 &

step "starting Gazebo and 4 PX4 drones on the launch site"
"$SAR/start_drones.sh" | grep -E "drone [0-3]:|did not start"

step "starting the camera bridge and 4 thermal detectors"
ros2 launch "$SAR/ros2/sar_bringup.launch.py" drones:=0,1,2,3 > "$L/ros2_bringup.log" 2>&1 &
wait_for "$L/ros2_bringup.log" "listening for PX4" 4 120 "the thermal detectors"

step "starting the coordinator (stop after $PEOPLE person/people)"
python3 -u "$SAR/ros2/sar_coordinator.py" --ros-args -p search_agl:=$AGL.0 -p search_speed:=$SPEED.0 \
    -p transit_agl:=35.0 -p speed:=10.0 -p loiter_s:=10.0 -p stop_after_targets:=$PEOPLE \
    > "$L/coordinator.log" 2>&1 &
wait_for "$L/coordinator.log" "watching search drone" 2 120 "the coordinator"

if [ "$BATTERY" = 1 ]; then
    step "battery failure armed: drone 0 at mission item 6"
    "$SAR/scenario_battery_fail.sh" 0 6 > "$L/scenario.log" 2>&1 &
fi

step "both search drones take off together"
cd "$SAR/ros2"
for d in 0 1; do
    region=$([ $d = 0 ] && echo west || echo east)
    python3 -u sar_mission.py --drone $d --region $region --radius $RADIUS --agl $AGL \
        --spacing $SPACING --speed $SPEED > "$L/mission_$d.log" 2>&1 &
done

# Show the key events as they happen until the confirmation drone is home (or 30 min).
# In its own process group (setsid), so the whole pipeline can be stopped together.
setsid bash -c 'tail -n 0 -F "$1/coordinator.log" "$1/scenario.log" 2>/dev/null \
    | grep --line-buffered -E "FLEET|CONFIRMED|UNCONFIRMED|NOT_FOUND|BATTERY|back on its pad|added .* trip|disarmed" \
    | sed -u -E "s/^\[INFO\] \[[0-9.]+\] \[sar_coordinator\]: //"' _ "$L" &
TAIL=$!
trap 'kill -- -$TAIL 2>/dev/null || true' EXIT
for _ in $(seq 1800); do
    sleep 1
    pgrep -f '^python3 -u sar_mission.py' >/dev/null && continue
    grep -qE "UNCONFIRMED" "$L/coordinator.log" || break           # nobody found: nothing to confirm
    tail -n 3 "$L/coordinator.log" | grep -q "back on its pad" && break
done
sleep 2
kill -- -$TAIL 2>/dev/null || true
step "mission finished. Photos: $SAR/detections   Logs: $L"
echo "The simulation is still running (dashboard too). Stop everything with: $SAR/stop_all.sh"
