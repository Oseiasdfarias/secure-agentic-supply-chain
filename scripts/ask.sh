#!/usr/bin/env bash
# Ask the orchestrator as a persona. usage: scripts/ask.sh analyst|supervisor "question"
set -euo pipefail
cd "$(dirname "$0")/.."
persona=${1:?usage: scripts/ask.sh analyst|supervisor "question"}
question=${2:?usage: scripts/ask.sh analyst|supervisor "question"}
token=$(scripts/token.sh "$persona")
body=$(python3 -c 'import json, sys; print(json.dumps({"prompt": sys.argv[1]}))' "$question")
curl -s "http://localhost:${PORT:-8080}/invocations" -H "Authorization: Bearer ${token}" \
  -H 'Content-Type: application/json' -d "$body"
echo
