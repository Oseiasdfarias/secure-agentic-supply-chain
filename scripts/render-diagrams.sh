#!/usr/bin/env bash
# Render docs/diagrams/models/*.js to PNG with headless Chrome.
# usage: scripts/render-diagrams.sh [out_dir] [name ...]   (default out_dir: docs/img, all diagrams)
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "${1:-$root/docs/img}"); shift || true
browser=${CHROME:-$(command -v google-chrome || command -v google-chrome-stable || command -v chromium || command -v chromium-browser || true)}
[[ -n $browser ]] || { echo "Chrome or Chromium not found on PATH. Install one, or set CHROME=/path/to/chrome" >&2; exit 1; }
names=("$@")
if [[ ${#names[@]} -eq 0 ]]; then
  for f in "$root"/docs/diagrams/models/*.js; do names+=("$(basename "$f" .js)"); done
fi
mkdir -p "$out"
flags=(--headless=new --disable-gpu --no-sandbox --hide-scrollbars --allow-file-access-from-files --virtual-time-budget=20000)
for name in "${names[@]}"; do
  url="file://$root/docs/diagrams/view.html?d=$name"
  size=$("$browser" "${flags[@]}" --window-size=6000,4000 --dump-dom "$url" 2>/dev/null | grep -o 'data-size="[0-9]*x[0-9]*"' | grep -o '[0-9]*x[0-9]*' || true)
  [[ -n $size ]] || { echo "layout did not finish for $name (check the model in the browser)" >&2; exit 1; }
  "$browser" "${flags[@]}" --force-device-scale-factor=1.5 --window-size="${size%x*},${size#*x}" --screenshot="$out/$name.png" "$url" >/dev/null 2>&1
  echo "$out/$name.png"
done
