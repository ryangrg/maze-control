#!/bin/bash
# Run the simulation checks on the Linux machine (Docs/coding_standard.md, section 9).
#   MAZE_CONTROL_RIG=user@host checks/rig_check.sh [--set "<session type>"]
# Copies Ubuntu/ from the working tree to a scratch folder there (never the rig's own program
# folder) and runs the maze, smoke and session checks with both programs. With --set it also
# runs that session type's conditions through main_ryan and main_2s2c_v2 and compares the captures.
# MAZE_CONTROL_RIG_PYTHON and MAZE_CONTROL_RIG_DIR override the interpreter and the folder.
cd "$(dirname "$0")/.." || exit 1
: "${MAZE_CONTROL_RIG:?set MAZE_CONTROL_RIG to user@host of the Linux machine}"
PY=${MAZE_CONTROL_RIG_PYTHON:-'~/anaconda3/envs/mazeControlpy11/bin/python'}
DIR=${MAZE_CONTROL_RIG_DIR:-maze-control-check}
SET=""; [ "$1" = "--set" ] && SET="$2"
rsync -a --delete --exclude __pycache__ --exclude sim_run --exclude '*.db' --exclude 'local_config.json' \
    --exclude 'actuator_parameters.json' Ubuntu/ "$MAZE_CONTROL_RIG:$DIR/" || exit 1
ssh -o ServerAliveInterval=30 "$MAZE_CONTROL_RIG" "PY=$PY DIR=$DIR SET='$SET' bash -s" <<'REMOTE'
cd ~/$DIR || exit 1
export MAZE_CONTROL_SIM=1 QT_QPA_PLATFORM=offscreen OMP_NUM_THREADS=1
OUT=$(mktemp -d /tmp/rig_check.XXXXXX); failed=0
run() { # name, program, module
    MAZE_CONTROL_SIM_PROGRAM=$2 MAZE_CONTROL_SIM_INSTANCE=50 MAZE_CONTROL_SIM_DIR=$OUT/$1 \
        timeout 600 $PY -m sim.$3 > $OUT/$1.log 2>&1
    if [ $? = 0 ]; then echo "passed  $3 ($2)"; else echo "FAILED  $3 ($2), see $OUT/$1.log"; failed=1; fi; }
run maze main_ryan maze_check
for program in main_ryan main_2s2c_v2; do
    run smoke_$program $program smoke
    run session_$program $program session_check
done
run log main_2s2c_v2 log_check  # only the program that logs through mazecontrol/log.py
run traffic main_2s2c_v2 traffic_check
run bus main_2s2c_v2 bus_check
run storage main_2s2c_v2 storage_check  # only the program that reads mazecontrol/storage.py
run upload main_2s2c_v2 upload_check  # the nightly upload, with a local folder standing in for Box
if [ -n "$SET" ]; then
    $PY -m sim.rat_batch $OUT/reference --workers 4 --first-instance 51 --only "$SET" > /dev/null &
    MAZE_CONTROL_SIM_PROGRAM=main_2s2c_v2 $PY -m sim.rat_batch $OUT/changed --workers 4 --first-instance 61 --only "$SET" > /dev/null &
    wait
    echo "$(grep -c 'problems=0' $OUT/reference/progress.txt) reference and $(grep -c 'problems=0' $OUT/changed/progress.txt) changed sessions passed their own checks"
    $PY -m sim.capture compare $OUT/reference/captures $OUT/changed/captures | tail -15 || failed=1
fi
[ $failed = 0 ] && echo "rig checks passed" || echo "RIG CHECKS FAILED (output in $OUT)"
exit $failed
REMOTE
