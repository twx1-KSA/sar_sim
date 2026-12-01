#!/usr/bin/env bash
# Scenario: a search drone's battery fails in the middle of its search.
#
#   ~/sar_sim/scenario_battery_fail.sh            # drone 0 fails at mission item 6
#   ~/sar_sim/scenario_battery_fail.sh 1 10       # drone 1 fails at mission item 10
#
# Start it after the search missions (it waits for the mission to start). When the drone reaches
# the given mission item, PX4's simulated battery is made to drain to empty within seconds. PX4's own
# low-battery failsafe then lands the drone where it is. The coordinator sees the drone leave mission
# mode and sends the backup drone to continue the search from the last waypoint the drone reached.
#
# PX4 SITL keeps parameters between runs, so the battery parameters are reset to PX4's defaults
# and saved to disk as soon as the drone has landed (and on Ctrl+C). They are reset at the start
# too, in case an earlier run was interrupted before it could restore them.

set -e
DRONE=${1:-0}
AT_ITEM=${2:-6}
PARAM=${PX4_DIR:-$HOME/PX4-Autopilot}/build/px4_sitl_default/bin/px4-param
LOG=$HOME/sar_sim/logs/mission_$DRONE.log

getp() { "$PARAM" --instance "$DRONE" show "$1" | awk -v p="$1" '$0 ~ p {print $NF; exit}'; }
setp() { "$PARAM" --instance "$DRONE" set "$1" "$2" >/dev/null; }
BAT_PARAMS="SIM_BAT_MIN_PCT SIM_BAT_DRAIN COM_LOW_BAT_ACT"

# Reset to PX4's defaults and write them to disk right away (PX4 otherwise saves with a delay, and
# stopping PX4 soon after would lose the reset).
restore() {
    "$PARAM" --instance "$DRONE" reset $BAT_PARAMS >/dev/null
    "$PARAM" --instance "$DRONE" save >/dev/null
    echo "drone $DRONE battery parameters reset to defaults and saved:" \
         "$(for p in $BAT_PARAMS; do printf '%s=%s ' "$p" "$(getp "$p")"; done)"
}
[ -n "$(getp SIM_BAT_MIN_PCT)" ] || { echo "ERROR: cannot read PX4 parameters of drone $DRONE (is it running?)"; exit 1; }
restore                     # start from a known state
trap restore EXIT
trap 'exit 1' INT TERM      # Ctrl+C / stop_all.sh: exit through the EXIT trap, so the reset still runs

echo "waiting for drone $DRONE to start its search ..."
# Only trust a mission log written after this script started (not the previous run's).
START=$(date +%s)
until [ -f "$LOG" ] && [ "$(stat -c %Y "$LOG")" -ge "$START" ] && grep -q "armed, mission started" "$LOG"; do
    sleep 1
done
echo "waiting for drone $DRONE to reach mission item $AT_ITEM ..."
item() { grep -oE "item [0-9]+/" "$LOG" | tail -n 1 | tr -dc '0-9'; }
until [ "$(item)" -ge "$AT_ITEM" ] 2>/dev/null; do
    grep -q "MISSION ENDED\|landed" "$LOG" && { echo "drone $DRONE ended its mission before item $AT_ITEM"; exit 1; }
    sleep 1
done

echo "$(date +%T) BATTERY FAILURE on drone $DRONE at mission item $(item): battery draining to empty"
setp COM_LOW_BAT_ACT 2      # land where it is at the critical level (avoids a straight-line RTL into the mountain)
setp SIM_BAT_DRAIN 20       # a full battery would empty in 20 s
setp SIM_BAT_MIN_PCT 0      # let it drop below the default 50 % floor

until grep -q "MISSION ENDED\|Disarmed" "$LOG"; do sleep 1; done
echo "$(date +%T) drone $DRONE has landed after the battery failure"
