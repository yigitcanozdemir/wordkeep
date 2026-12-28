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
asked=$type
case $type in text/plain*) type=UTF8_STRING ;; esac

tmp=$(mktemp -d "${XDG_RUNTIME_DIR:?}/wordkeep-clipboard.XXXXXX") || exec "$real" "$@"
trap 'rm -rf "${tmp:?}"' EXIT
if [ "$me" = wl-copy ]; then
    # Half a text is never handed out. On a failure the engine keeps the text and says so.
    cat > "$tmp/text" || exit 1
    # xclip stays behind to hand the text out, so it must not hold on to our output.
    xclip -selection clipboard -t "$type" -i < "$tmp/text" > /dev/null 2>&1 || "$real" "$@" < "$tmp/text"
    exit
fi
read_as() { xclip -selection clipboard -o -t "$1" > "$tmp/$2" 2> "$tmp/error"; }
if ! read_as TARGETS types; then
    if grep -q 'not available' "$tmp/error"; then
        echo "Nothing is copied" >&2  # the words of the real one, which the engine knows
        exit 1
    fi
elif [ -n "$list" ]; then
    # Only the types that hold something: X11 also lists questions such as TIMESTAMP.
    grep -E '/|STRING$|^TEXT$' "$tmp/types" && exit
elif read_as "$type" text || read_as "$asked" text; then
    cat "$tmp/text"
    exit
fi
"$real" "$@"
