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
export VOXTYPE_GGUF_WORKER="$dir/voxtype-$build.gguf-worker"
exec "$dir/voxtype-$build" "$@"
