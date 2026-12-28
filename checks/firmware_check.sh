#!/bin/bash
# Compile the Arduino firmware in Arduino/legacy/v2 for the Nano, one build for each board ID.
#   checks/firmware_check.sh              compile only
#   checks/firmware_check.sh --keep DIR   also keep the .hex files in DIR, named by board ID
# Needs arduino-cli (the Arduino IDE has one inside it) with the arduino:avr core, and the
# libraries ArduinoModbus, ArduinoRS485, EEPROMEx and AccelStepper in the sketchbook folder.
# Set ARDUINO_CLI or ARDUINO_LIBRARIES to use others. Nothing is uploaded to a board.
cd "$(dirname "$0")/.." || exit 1
CLI=${ARDUINO_CLI:-$(command -v arduino-cli)}
IDE_CLI="/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli"
[ -z "$CLI" ] && [ -x "$IDE_CLI" ] && CLI=$IDE_CLI
[ -z "$CLI" ] && { echo "arduino-cli not found; set ARDUINO_CLI"; exit 1; }
LIBRARIES=${ARDUINO_LIBRARIES:-$("$CLI" config get directories.user)/libraries}
FQBN=arduino:avr:nano
KEEP=""; [ "$1" = "--keep" ] && KEEP=$2 && mkdir -p "$KEEP"
V2=Arduino/legacy/v2
failed=0

echo "== shared header"
for sketch in SyringePumpControl_v2 LightControl_v2; do
    cmp -s "$V2/ActuatorControl_v2/MazeBus.h" "$V2/$sketch/MazeBus.h" \
        || { echo "MazeBus.h differs in $sketch"; failed=1; }
done

# sketch, then the board IDs it is built for (the IDs in Ubuntu/main_2s2c_v2.py)
build() {
    sketch=$1; shift
    for id in "$@"; do
        out=$(mktemp -d)
        if "$CLI" compile --fqbn "$FQBN" --libraries "$LIBRARIES" --warnings default \
            --build-property "compiler.cpp.extra_flags=-DNODE_ID=$id" \
            --output-dir "$out" "$V2/$sketch" > "$out/log" 2>&1; then
            size=$(grep -o 'Sketch uses [0-9]* bytes' "$out/log")
            ram=$(grep -o 'leaving [0-9]* bytes' "$out/log")
            echo "ok      $sketch, ID $id: $size, $ram for local variables"
            [ -n "$KEEP" ] && cp "$out/$sketch.ino.hex" "$KEEP/${sketch}_id$id.hex"
        else
            echo "FAILED  $sketch, ID $id"; tail -n 30 "$out/log"; failed=1
        fi
        rm -rf "$out"
        [ -z "$KEEP" ] && break  # without --keep one build shows that the sketch compiles
    done
}
echo "== compile"
build ActuatorControl_v2 1 2 3 5 6 7 9 10 11 13 14 15 18 19 20 17
build SyringePumpControl_v2 4 16 12 8
build LightControl_v2 21

[ $failed = 0 ] && echo "firmware checks passed" || { echo "FIRMWARE CHECKS FAILED"; exit 1; }
