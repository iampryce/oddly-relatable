#!/bin/bash
# build_format.sh <landscape|shorts> [music.mp3] : Video 1 in a YouTube-ready shape (video1_<fmt>.mp4). A thin wrapper around build.py.
set -e; HERE=$(cd "$(dirname "$0")" && pwd); OUT=${OUT:-$PWD}
exec python3 "$HERE/build.py" "$HERE/video1_v5walk.json" "$1" "$OUT/video1_$1.mp4" --work "$OUT/work" ${2:+--music "$2"} ${SKIP_RENDER:+--skip-draw}
