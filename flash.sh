#!/bin/bash
# Digispark (ATtiny85) one-shot / watch flasher for Apple Silicon macOS.
# Compiles a .ino payload and auto-flashes it the moment the board is plugged in.
#
# Usage:
#   ./flash.sh payloads/example.ino          # compile + flash once
#   ./flash.sh payloads/example.ino --watch  # recompile+reflash on every save; flash board after board
#   ./flash.sh --compile-only payloads/x.ino # just build the .hex, no flash
#
# Flags:
#   --watch         after each flash, loop and re-arm; also recompiles when the file changes
#   --compile-only  build the hex and stop (no micronucleus)
#   --fqbn <fqbn>   override board (default digistump:avr:digispark-tiny)
#   --help

set -u

FQBN="digistump:avr:digispark-tiny"
WATCH=0
COMPILE_ONLY=0
SKETCH=""

die() { echo "error: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --watch)         WATCH=1 ;;
    --compile-only)  COMPILE_ONLY=1 ;;
    --fqbn)          shift; FQBN="${1:-}"; [ -n "$FQBN" ] || die "--fqbn needs a value" ;;
    --help|-h)       sed -n '2,20p' "$0"; exit 0 ;;
    -*)              die "unknown flag: $1" ;;
    *)               SKETCH="$1" ;;
  esac
  shift
done

[ -n "$SKETCH" ] || die "give a .ino file, e.g. ./flash.sh payloads/example.ino  (see --help)"
command -v arduino-cli >/dev/null || die "arduino-cli not on PATH"
command -v micronucleus >/dev/null || die "micronucleus not on PATH"

# Resolve to an absolute path to the .ino
case "$SKETCH" in
  /*) : ;;
  *)  SKETCH="$(pwd)/$SKETCH" ;;
esac
[ -f "$SKETCH" ] || die "no such file: $SKETCH"

BUILD_ROOT="$(mktemp -d /tmp/digiflash.XXXXXX)"
trap 'rm -rf "$BUILD_ROOT"' EXIT

# arduino-cli requires the .ino to sit inside a folder of the same basename.
mtime() { stat -f %m "$1" 2>/dev/null || echo 0; }

compile() {
  # $1 = source .ino ; echoes hex path on success, returns nonzero on failure
  local src="$1" base name dir hex
  base="$(basename "$src")"
  name="${base%.ino}"
  dir="$BUILD_ROOT/$name"
  rm -rf "$dir"; mkdir -p "$dir"
  cp "$src" "$dir/$name.ino"
  if ! arduino-cli compile --fqbn "$FQBN" --output-dir "$dir/out" "$dir" >"$BUILD_ROOT/compile.log" 2>&1; then
    echo "---- compile FAILED ----" >&2
    tail -25 "$BUILD_ROOT/compile.log" >&2
    return 1
  fi
  grep -E "Sketch uses|Global variables" "$BUILD_ROOT/compile.log" >&2
  hex="$dir/out/$name.ino.hex"
  [ -f "$hex" ] || { echo "no hex produced" >&2; return 1; }
  echo "$hex"
}

flash() {
  # $1 = hex path
  echo ">> Arming flasher. Plug the board in (via the USB-C->USB-A adapter) when prompted."
  micronucleus --run "$1"
}

if [ "$COMPILE_ONLY" = 1 ]; then
  hex="$(compile "$SKETCH")" || exit 1
  echo "hex: $hex"
  cp "$hex" "${SKETCH%.ino}.hex"
  echo "copied -> ${SKETCH%.ino}.hex"
  exit 0
fi

if [ "$WATCH" = 0 ]; then
  hex="$(compile "$SKETCH")" || exit 1
  flash "$hex"
  exit $?
fi

# -------- watch mode --------
echo "Watching $SKETCH  (Ctrl-C to stop)."
echo "Edit + save the file to rebuild; plug in a board each time it says so."
last=""
while true; do
  cur="$(mtime "$SKETCH")"
  if [ "$cur" != "$last" ]; then
    last="$cur"
    echo; echo "==== building $(date '+%H:%M:%S') ===="
    if hex="$(compile "$SKETCH")"; then
      flash "$hex" || echo ">> flash attempt ended (timeout/replug to retry)."
      echo ">> Done. Save the file again to rebuild, or plug in another board to re-flash the same payload."
      # re-arm for another board with the same (unchanged) hex
      while [ "$(mtime "$SKETCH")" = "$last" ]; do
        flash "$hex" || true
      done
    else
      echo ">> Fix the error and save again."
      # wait for next save
      while [ "$(mtime "$SKETCH")" = "$last" ]; do sleep 1; done
    fi
  fi
  sleep 1
done
