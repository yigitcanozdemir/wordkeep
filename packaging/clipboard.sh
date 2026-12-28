#!/bin/sh
# Stands in for wl-copy and wl-paste, which the engine calls about five times for one dictation.
# GNOME lets only the window in front use the clipboard, so the real ones open an invisible window for a moment.
# That takes the focus: browsers redraw their side bars, and an "Unknown" app flashes in the dock.
# xclip needs no window, and GNOME hands its clipboard on to every app. If it fails, the real one does the work.
# Knows only what Voxtype asks for: "wl-copy --type T", "wl-paste --list-types", "wl-paste --no-newline --type T".
set -u
me=${0##*/} real=/usr/bin/${0##*/} type=UTF8_STRING before='' list=''
for a in "$@"; do
    case $before in --type) type=$a ;; esac
    case $a in --list-types) list=1 ;; --type | --no-newline) ;; -*) exec "$real" "$@" ;; esac
    before=$a
done
case $type in text/plain*) type=UTF8_STRING ;; esac

tmp=$(mktemp -d "${XDG_RUNTIME_DIR:?}/wordkeep-clipboard.XXXXXX") || exec "$real" "$@"
trap 'rm -rf "${tmp:?}"' EXIT
if [ "$me" = wl-copy ]; then
    cat > "$tmp/text"
    # xclip stays behind to hand the text out, so it must not hold on to our output.
    xclip -selection clipboard -t "$type" -i < "$tmp/text" > /dev/null 2>&1 || "$real" "$@" < "$tmp/text"
    exit
fi
[ -z "$list" ] || type=TARGETS
if xclip -selection clipboard -o -t "$type" > "$tmp/text" 2> "$tmp/error"; then
    # Of the types, only those that hold something: X11 also lists questions such as TIMESTAMP.
    if [ -n "$list" ]; then grep -E '/|^UTF8_STRING$' "$tmp/text"; else cat "$tmp/text"; fi
elif grep -q 'not available' "$tmp/error"; then
    echo "Nothing is copied" >&2  # the words of the real one, which the engine knows
    exit 1
else
    "$real" "$@"
fi
