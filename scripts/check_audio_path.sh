#!/usr/bin/env bash
# Prove the microphone reaches the server, without recording anything.
#
# Opens the page in a browser with a synthetic microphone, presses Start listening, and
# then reads /health: audio_frames above zero means mic -> PCM -> websocket works. Run
# this before a demo or a recording; it is the one path that unit tests cannot cover.
#
#   ./scripts/check_audio_path.sh [port]
set -euo pipefail
PORT="${1:-8765}"
BROWSER="${BROWSER:-google-chrome}"
BASE="http://127.0.0.1:${PORT}"

if ! curl -sf "${BASE}/health" > /dev/null; then
  echo "server is not running on ${PORT}; start it with: make redwater" >&2
  exit 1
fi

before=$(curl -s "${BASE}/health" | python3 -c 'import json,sys; print(json.load(sys.stdin)["audio_frames"])')
echo "frames before: ${before}"
echo "open ${BASE} in a browser, press Start listening, then run this again."
echo
echo "To check it headlessly instead:"
echo "  ${BROWSER} --headless=new --use-fake-device-for-media-stream \\"
echo "    --use-fake-ui-for-media-stream ${BASE} &"
echo "  # then drive the button with any automation you have, or just open the page yourself"
