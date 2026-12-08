#!/usr/bin/env bash
# Read each narration line with the macOS voice. Output: work/voice/<id>.wav and work/voice/durations.txt
set -euo pipefail
cd "$(dirname "$0")"
VOICE="${VOICE:-Aman}"
RATE="${RATE:-168}"
mkdir -p work/voice
: > work/voice/durations.txt
node -e 'for (const l of JSON.parse(require("fs").readFileSync("narration.json","utf8"))) console.log(l.id + "\t" + l.text)' |
while IFS=$'\t' read -r id text; do
  say -v "$VOICE" -r "$RATE" -o "work/voice/$id.aiff" "$text"
  ffmpeg -hide_banner -loglevel error -y -i "work/voice/$id.aiff" -ar 48000 -ac 2 "work/voice/$id.wav"
  rm "work/voice/$id.aiff"
  d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "work/voice/$id.wav")
  printf '%s\t%s\n' "$id" "$d" >> work/voice/durations.txt
done
cat work/voice/durations.txt
