#!/bin/bash
# Pictures of the real app and overlay, in a hidden GNOME desktop with made-up data.
# Usage: scripts/shots.sh <folder>. Takes about 20 seconds. Needs gnome-shell 50.
# Nothing of yours is read: home, settings, session bus and runtime folder are all temporary.
set -euo pipefail
out=$(mkdir -p "${1:?usage: scripts/shots.sh <folder>}" && cd "$1" && pwd)
repo=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
# The hidden desktops leave their microphone helpers behind. Only those that run in our folder are ended.
# shellcheck disable=SC2329  # the trap calls it
finish() {
    for p in $(pgrep -f voxtype-audio-bridge); do
        if grep -qzF "XDG_RUNTIME_DIR=$tmp/" "/proc/$p/environ" 2>/dev/null; then kill "$p" 2>/dev/null || true; fi
    done
    rm -rf "${tmp:?}"
}
trap finish EXIT

desk() { # name, look, screen size
    local h="$tmp/$1"
    mkdir -p "$h/run/voxtype" "$h/.config" "$h/.local/share/fonts" "$h/.local/share/gnome-shell/extensions"
    chmod 700 "$h/run"
    cp "$repo/fonts/MonaSans.ttf" "$h/.local/share/fonts/"
    cp -R "$repo/overlay" "$h/.local/share/gnome-shell/extensions/wordkeep@wordkeep.local"
    # The private bus also stands in for the system one: on the real one this desktop would mount disks and talk to the login screen.
    env -u DISPLAY -u WAYLAND_DISPLAY -u PULSE_SERVER HOME="$h" XDG_RUNTIME_DIR="$h/run" XDG_CONFIG_HOME="$h/.config" \
        XDG_DATA_HOME="$h/.local/share" XDG_STATE_HOME="$h/.state" XDG_CACHE_HOME="$h/.cache" PYTHONDONTWRITEBYTECODE=1 \
        timeout 45 dbus-run-session -- sh -c 'DBUS_SYSTEM_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS exec python3 "$@"' sh "$repo/scripts/shots.py" "$1" "$2" "$3" "$out" > "$tmp/$1.log" 2>&1 ||
        { echo "$1 failed:" >&2; grep -vE 'dbus|portal|WARNING' "$tmp/$1.log" | tail -20 >&2; return 1; }
    if grep -A12 Traceback "$tmp/$1.log" >&2; then return 1; fi
    if [ -n "${KEEP_LOGS:-}" ]; then cp "$tmp/$1.log" "$out/"; fi
}

desk white white 1160x860 & a=$!
desk black black 1160x860 & b=$!
desk narrow black 640x860 & c=$!
bad=0
for p in $a $b $c; do wait "$p" || bad=1; done
ls "$out"/*.png
exit $bad
