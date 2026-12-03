#!/usr/bin/env bash
# Usage: tools/edit_take.sh INPUT OUTPUT START END CROP
#   START/END: trim points in seconds
#   CROP: ffmpeg crop on the upright source before rotating, e.g. 1792:1008:64:0
#         (keep 16:9; a smaller height trims the bottom of the shot)
# The horizontal take is turned 90 degrees clockwise to fill the vertical
# frame, exactly as the reference places it.
# Output: 720x1280 vertical (same as the reference) video with the controller overlay.
set -euo pipefail
in=$1; out=$2; ss=$3; to=$4; crop=$5
dir=$(cd "$(dirname "$0")" && pwd)
# iPhone HDR (HLG / bt2020) -> SDR bt709 like the reference
trc=$(ffprobe -v error -select_streams v:0 -show_entries stream=color_transfer -of default=nw=1:nk=1 "$in")
sdr=""
if [ "$trc" = "arib-std-b67" ] || [ "$trc" = "smpte2084" ]; then
  sdr="setparams=color_trc=bt2020-10,colorspace=all=bt709:iall=bt2020:itrc=bt2020-10:format=yuv420p:fast=0,"
fi
ov=$(mktemp --suffix=.png)
python3 "$dir/make_overlay.py" "$ov"
ffmpeg -v error -y -ss "$ss" -to "$to" -i "$in" -i "$ov" \
  -filter_complex "[0:v]${sdr}crop=$crop,transpose=1,scale=720:1280:flags=lanczos,setsar=1[v];[v][1:v]overlay=0:0,format=yuv420p[out]" \
  -map "[out]" -map 0:a? -c:v libx264 -preset slow -crf 18 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -r 30 -c:a aac -b:a 192k -movflags +faststart "$out"
rm -f "$ov"
