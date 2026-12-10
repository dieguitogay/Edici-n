#!/bin/bash
# Genera un "ding" sintético y lo coloca en cada llegada de notificación.
set -e
OUT=${1:-ding_track.wav}; TMP=$(mktemp -d)
ffmpeg -y -loglevel error -f lavfi -i "aevalsrc='(0.55*sin(2*PI*1760*t)+0.30*sin(2*PI*2637*t)+0.15*sin(2*PI*3520*t))*min(1,t*400)*exp(-t*11)':s=48000:d=0.6" -ac 2 "$TMP/ding.wav"
T=(0.25 0.95 1.55 2.05 2.5 2.88 3.22 3.52 3.8 4.05 4.28 4.5 4.7 4.9 5.08 5.26 5.44 5.62 5.8 5.98 6.16 6.34)
IN=(); F=""; i=0
for t in "${T[@]}"; do
  ms=$(awk "BEGIN{printf \"%d\", $t*1000}")
  vol=$(awk "BEGIN{v=0.9-$i*0.025; if(v<0.4)v=0.4; print v}")
  IN+=(-i "$TMP/ding.wav"); F+="[$i]adelay=${ms}|${ms},volume=${vol}[a$i];"; i=$((i+1))
done
M=""; for ((k=0;k<i;k++)); do M+="[a$k]"; done
ffmpeg -y -loglevel error "${IN[@]}" -filter_complex "${F}${M}amix=inputs=$i:normalize=0,alimiter=limit=0.9,apad=whole_dur=8[o]" -map "[o]" -t 8 "$OUT"
rm -rf "$TMP"
