#!/usr/bin/env bash
# Run the recomp on an isolated virtual display with game-only null audio.
#
# - Video: Xvfb on $TOOHUMAN_VDISPLAY (default :99). The desktop display is untouched.
# - Audio: SDL uses ALSA's "null" PCM for this game process only. The system default
#   sink (and every other application's audio) is never changed.
#   Do NOT use SDL_AUDIODRIVER=dummy: the guest audio worker needs a timed device
#   and stalls boot when SDL does not drive callbacks.
set -euo pipefail

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
display=${TOOHUMAN_VDISPLAY:-:99}
screen=${TOOHUMAN_VSCREEN:-1920x1080x24}

started_xvfb=""
if ! xdpyinfo -display "$display" >/dev/null 2>&1; then
  Xvfb "$display" -screen 0 "$screen" -nolisten tcp \
    >"${TMPDIR:-/tmp}/toohuman-xvfb${display#:}.log" 2>&1 &
  started_xvfb=$!
  for _ in $(seq 1 50); do
    xdpyinfo -display "$display" >/dev/null 2>&1 && break
    sleep 0.1
  done
  if ! xdpyinfo -display "$display" >/dev/null 2>&1; then
    echo "[virtual] Xvfb failed to start on $display" >&2
    exit 1
  fi
  echo "[virtual] started Xvfb on $display"
fi

cleanup() {
  if [ -n "$started_xvfb" ]; then
    kill "$started_xvfb" 2>/dev/null || true
  fi
}
trap cleanup EXIT

echo "[virtual] display $display; game audio -> ALSA null (system sinks untouched)"
export DISPLAY="$display"
export SDL_VIDEO_DRIVER=x11
export SDL_AUDIODRIVER=alsa
export SDL_AUDIO_ALSA_DEFAULT_PLAYBACK_DEVICE=null
# launch.py expects the optional duration before game flags. Insert 0 when the
# caller gave only flags (or nothing).
if [ "$#" -eq 0 ] || [ "${1#-}" != "$1" ]; then
  set -- 0 "$@"
fi
duration=$1
shift
# On the virtual display, FIFO presentation only adds latency: with vsync off
# the ~33ms region lasted ~20s longer before the guest-side ramp. Explicit
# --vsync flags from the caller come later and win.
"$repo_dir/run_game_reliable.sh" "$duration" --vsync=false "$@"
