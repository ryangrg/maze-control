#!/bin/bash
# Run the simulation checks on the Linux machine (Docs/coding_standard.md, section 9).
#   MAZE_CONTROL_RIG=user@host checks/rig_check.sh [--set "<session type>"]
#   MAZE_CONTROL_RIG=user@host checks/rig_check.sh --reference        (about 40 minutes)
#   MAZE_CONTROL_RIG=user@host checks/rig_check.sh --make-reference   (about 40 minutes)
# Copies Ubuntu/ from the working tree to a scratch folder there (never the rig's own program
# folder) and runs the maze, smoke and session checks with both programs. With --set it also
# runs that session type's conditions through main_ryan and main_2s2c_v2 and compares the captures.
# With --reference it runs the sessions named in checks/reference_runs.txt through
# main_2s2c_v2 and compares everything they write with the reference set, which is kept on
# that machine in ~/maze-control-reference and identified by checks/reference_digest.json.
# With --make-reference it makes a new reference set from the working tree (the old one is
# kept under a dated name) and rewrites checks/reference_digest.json: do that only for a
# change that is meant to alter what a session writes, and commit the digest with it.
# MAZE_CONTROL_RIG_PYTHON and MAZE_CONTROL_RIG_DIR override the interpreter and the folder.
cd "$(dirname "$0")/.." || exit 1
: "${MAZE_CONTROL_RIG:?set MAZE_CONTROL_RIG to user@host of the Linux machine}"
PY=${MAZE_CONTROL_RIG_PYTHON:-'~/anaconda3/envs/mazeControlpy11/bin/python'}
DIR=${MAZE_CONTROL_RIG_DIR:-maze-control-check}
SET=""; [ "$1" = "--set" ] && SET="$2"
REF=""; case "$1" in (--reference) REF=check ;; (--make-reference) REF=make ;; esac
rsync -a --delete --exclude __pycache__ --exclude sim_run --exclude '*.db' --exclude 'local_config.json' \
    --exclude 'actuator_parameters.json' Ubuntu/ "$MAZE_CONTROL_RIG:$DIR/" || exit 1
if [ -n "$REF" ]; then
    scp -q checks/reference_runs.txt checks/reference_digest.json "$MAZE_CONTROL_RIG:$DIR/" 2>/dev/null ||
        scp -q checks/reference_runs.txt "$MAZE_CONTROL_RIG:$DIR/" || exit 1
    ssh -o ServerAliveInterval=30 "$MAZE_CONTROL_RIG" "PY=$PY DIR=$DIR REF=$REF bash -s" <<'REMOTE' || exit 1
cd ~/$DIR || exit 1
export MAZE_CONTROL_SIM=1 QT_QPA_PLATFORM=offscreen OMP_NUM_THREADS=1 MAZE_CONTROL_SIM_PROGRAM=main_2s2c_v2
STORE=~/maze-control-reference; OUT=$(mktemp -d /tmp/rig_reference.XXXXXX)
# The limit is kept on this machine, so a run that stands still ends even when the
# connection that started it has dropped. timeout signals the batch and its sessions.
timeout -k 30 5400 $PY -m sim.rat_batch $OUT --workers 6 --first-instance 71 --names reference_runs.txt > /dev/null
[ $? -ge 124 ] && { echo "REFERENCE RUN STOPPED at its time limit (output in $OUT)"; exit 1; }
passed=$(grep -c 'problems=0' $OUT/progress.txt); total=$(grep -c . reference_runs.txt)
echo "$passed of $total sessions passed their own checks"
[ "$passed" = "$total" ] || { echo "REFERENCE RUN FAILED (output in $OUT)"; exit 1; }
if [ $REF = make ]; then
    [ -d $STORE/captures ] && mv $STORE/captures $STORE/captures.$(date +%Y%m%d_%H%M%S)
    mkdir -p $STORE && cp -r $OUT/captures $STORE/captures
    $PY -m sim.capture digest $STORE/captures > reference_digest.json
    echo "new reference set in $STORE/captures"
else
    $PY -m sim.capture verify $STORE/captures reference_digest.json || exit 1
    $PY -m sim.capture compare $STORE/captures $OUT/captures | tail -25 || exit 1
fi
REMOTE
    if [ $REF = make ]; then
        scp -q "$MAZE_CONTROL_RIG:$DIR/reference_digest.json" checks/reference_digest.json || exit 1
        echo "checks/reference_digest.json rewritten: commit it with the change"
    fi
    exit 0
fi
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
    run button_$program $program button_check  # the window's buttons, clicked as an operator would
done
run log main_2s2c_v2 log_check  # only the program that logs through mazecontrol/log.py
run traffic main_2s2c_v2 traffic_check
run bus main_2s2c_v2 bus_check
run post main_2s2c_v2 post_check  # posted commands under the frame-locked clock
run pairs main_2s2c_v2 pairs_check  # every session type's start-and-goal pairs, against the recorded digest
run storage main_2s2c_v2 storage_check  # only the program that reads mazecontrol/storage.py
run upload main_2s2c_v2 upload_check  # the nightly upload, with a local folder standing in for Box
run pi_cards main_2s2c_v2 pi_cards_check  # the Pi backups and the card writer's window, with no Pi and no card
run rig_tests main_2s2c_v2 rig_tests_check  # the rig checker's tests, against the device models
run rig_checker main_2s2c_v2 rig_checker_check  # the rig checker's window, clicked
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
