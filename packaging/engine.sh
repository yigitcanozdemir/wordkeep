#!/bin/sh
# Starts the build of Voxtype that this computer can run: graphics card, newer processor, or any processor.
dir=/usr/lib/wordkeep/engine
build=baseline
if grep -qw avx2 /proc/cpuinfo; then
    build=avx2
    for card in /dev/dri/renderD*; do
        if [ -r "$card" ]; then build=vulkan; fi
    done
fi
# On GNOME the usual clipboard tools flash a window. Ours do not; see clipboard.sh.
case "${XDG_CURRENT_DESKTOP:-}" in
    *GNOME*) if [ -n "${DISPLAY:-}" ] && command -v xclip > /dev/null; then PATH="$dir/clipboard:$PATH"; export PATH; fi ;;
esac
export VOXTYPE_GGUF_WORKER="$dir/voxtype-$build.gguf-worker"
exec "$dir/voxtype-$build" "$@"
