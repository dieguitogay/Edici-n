#!/usr/bin/env bash
# Usage: tools/edit_take.sh INPUT OUTPUT START END CROP
#   START/END: trim points in seconds
#   CROP: ffmpeg crop on the upright source, e.g. 608:1080:696:0 (9:16 window)
# Output: 720x1280 vertical (same as the reference) video with the controller overlay.
set -euo pipefail
in=$1; out=$2; ss=$3; to=$4; crop=$5
dir=$(cd "$(dirname "$0")" && pwd)
ov=$(mktemp --suffix=.png)
python3 "$dir/make_overlay.py" "$ov"
ffmpeg -v error -y -ss "$ss" -to "$to" -i "$in" -i "$ov" \
  -filter_complex "[0:v]crop=$crop,scale=720:1280:flags=lanczos,setsar=1[v];[v][1:v]overlay=0:0,format=yuv420p[out]" \
  -map "[out]" -map 0:a? -c:v libx264 -preset slow -crf 18 -r 30 -c:a aac -b:a 192k -movflags +faststart "$out"
rm -f "$ov"
