#!/usr/bin/env bash
# Parse every Mermaid diagram of site/diagrams/ with the Mermaid CLI (the same engine GitHub and the site use).
# Needs Node.js. Set CHROME=/path/to/chrome to use an installed browser instead of Puppeteer's download.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
config="$out/puppeteer.json"
if [[ -n "${CHROME:-}" ]]; then
  printf '{"executablePath":"%s","args":["--no-sandbox"]}' "$CHROME" > "$config"
else
  printf '{"args":["--no-sandbox"]}' > "$config"
fi
status=0
for source in site/diagrams/*.mmd; do
  if npx -y @mermaid-js/mermaid-cli@11 -q -p "$config" -i "$source" -o "$out/$(basename "$source" .mmd).svg" >/dev/null 2>"$out/err"; then
    echo "ok    $source"
  else
    echo "FAIL  $source"; sed 's/^/      /' "$out/err" | head -5; status=1
  fi
done
exit $status
