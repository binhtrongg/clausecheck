#!/usr/bin/env bash
# Turns the recording from record_demo.ts into docs/assets/demo.gif (+ demo.mp4).
# The wait for the first words (submit -> first text) is played at SPEEDUP x.
#
#   scripts/demo/make_gif.sh [input_dir]     (default: $TMPDIR/clausecheck-demo)
set -euo pipefail

IN_DIR="${1:-${DEMO_OUT_DIR:-${TMPDIR:-/tmp}/clausecheck-demo}}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="$REPO_ROOT/docs/assets"
WIDTH=800
FPS=10
SPEEDUP=4
MAX_SECONDS=20
MAX_GIF_BYTES=$((5 * 1024 * 1024))
MAX_MP4_BYTES=$((10 * 1024 * 1024))
LEAD_IN=0.3   # seconds of the empty page kept before the consent dialog
PAD=0.3       # seconds kept at normal speed on each side of the fast-forwarded part

mkdir -p "$OUT_DIR"
read -r START SUBMIT FIRST_TEXT END < <(python3 -I - "$IN_DIR/marks.json" "$LEAD_IN" "$PAD" <<'PY'
import json, sys
marks = json.load(open(sys.argv[1]))
lead, pad = float(sys.argv[2]), float(sys.argv[3])
print(max(marks["consent_shown"] - lead, 0), marks["submitted"] + pad,
      marks["first_text"] - pad, marks["end"])
PY
)

SCALE="fps=$FPS,scale=$WIDTH:-1:flags=lanczos"
FILTER="[0:v]split=3[a][b][c];
[a]trim=${START}:${SUBMIT},setpts=PTS-STARTPTS[v1];
[b]trim=${SUBMIT}:${FIRST_TEXT},setpts=(PTS-STARTPTS)/${SPEEDUP}[v2];
[c]trim=${FIRST_TEXT}:${END},setpts=PTS-STARTPTS[v3];
[v1][v2][v3]concat=n=3:v=1:a=0,${SCALE}[v]"

# Two-pass palette: the app is mostly white, so a global palette keeps text sharp.
ffmpeg -y -loglevel error -i "$IN_DIR/demo.webm" \
  -filter_complex "${FILTER};[v]split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" \
  -loop 0 "$OUT_DIR/demo.gif"

ffmpeg -y -loglevel error -i "$IN_DIR/demo.webm" \
  -filter_complex "${FILTER}" -map "[v]" \
  -c:v libx264 -pix_fmt yuv420p -crf 26 -movflags +faststart "$OUT_DIR/demo.mp4"

duration="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT_DIR/demo.gif")"
gif_bytes="$(stat -f%z "$OUT_DIR/demo.gif" 2>/dev/null || stat -c%s "$OUT_DIR/demo.gif")"
mp4_bytes="$(stat -f%z "$OUT_DIR/demo.mp4" 2>/dev/null || stat -c%s "$OUT_DIR/demo.mp4")"
echo "demo.gif: ${duration}s, ${gif_bytes} bytes; demo.mp4: ${mp4_bytes} bytes"

python3 -I - "$duration" "$MAX_SECONDS" "$gif_bytes" "$MAX_GIF_BYTES" <<'PY'
import sys
duration, max_seconds, size, max_size = map(float, sys.argv[1:])
if duration > max_seconds or size > max_size:
    sys.exit("demo.gif is over the limit (duration or size)")
PY
if [ "$mp4_bytes" -ge "$MAX_MP4_BYTES" ]; then
  echo "demo.mp4 is over 10 MB; not committing it" >&2
  rm -f "$OUT_DIR/demo.mp4"
fi
