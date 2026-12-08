#!/usr/bin/env bash
# Make an original, quiet music bed from sine tones (no samples, no licence needed).
# Four chords, 8 seconds each, with a smooth swell, a soft high pulse, an echo, and a low-pass filter.
# Output: work/music.wav, LENGTH seconds long (default 240).
set -euo pipefail
cd "$(dirname "$0")"
LENGTH="${LENGTH:-240}"
mkdir -p work/music
# Chords (Hz): Cmaj9, Am9, Fmaj9, G6/9 — root, fifth, third, seventh or ninth, an octave up for air.
chords=(
  "130.81 196.00 329.63 493.88 587.33"
  "110.00 164.81 261.63 392.00 493.88"
  "87.31 130.81 220.00 329.63 392.00"
  "98.00 146.83 246.94 329.63 440.00"
)
i=0
for c in "${chords[@]}"; do
  read -r a b d e f <<<"$c"
  env="(1-cos(2*PI*t/8))/2"
  pad="0.22*sin(2*PI*$a*t)+0.16*sin(2*PI*$b*t)+0.12*sin(2*PI*$d*t)+0.08*sin(2*PI*$e*t)+0.05*sin(2*PI*$f*t)"
  # A soft high note on each beat (72 bpm), the fifth two octaves up, quickly fading.
  pulse="0.035*sin(2*PI*($b*4)*t)*exp(-6*mod(t,0.8333))"
  ffmpeg -hide_banner -loglevel error -y -f lavfi \
    -i "aevalsrc=exprs='($pad)*$env+$pulse':s=48000:d=8" "work/music/c$i.wav"
  i=$((i+1))
done
printf "file 'c0.wav'\nfile 'c1.wav'\nfile 'c2.wav'\nfile 'c3.wav'\n" > work/music/list.txt
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i work/music/list.txt work/music/loop.wav
ffmpeg -hide_banner -loglevel error -y -stream_loop -1 -i work/music/loop.wav -t "$LENGTH" \
  -af "aecho=0.8:0.7:420|900:0.3|0.18,lowpass=f=2400,highpass=f=60,volume=0.9,afade=t=in:d=3,afade=t=out:st=$((LENGTH-5)):d=5,aformat=channel_layouts=stereo" \
  -ar 48000 work/music.wav
ffprobe -v error -show_entries format=duration:stream=channels -of default=nw=1 work/music.wav
