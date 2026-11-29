#!/usr/bin/env bash
# Ask the orchestrator as a persona. usage: scripts/ask.sh analyst|supervisor "question"
# The token and the body go to curl on stdin (never on the command line, so not visible in `ps`).
set -euo pipefail
cd "$(dirname "$0")/.."
persona=${1:?usage: scripts/ask.sh analyst|supervisor "question"}
question=${2:?usage: scripts/ask.sh analyst|supervisor "question"}
token=$(scripts/token.sh "$persona")
python3 - "$token" "$question" <<'PY' | curl -s "http://localhost:${PORT:-8080}/invocations" -K -
import json, sys
token, question = sys.argv[1], sys.argv[2]
q = lambda s: json.dumps(s)  # curl config strings use JSON-compatible escaping for quotes/backslashes
print(f'header = {q("Authorization: Bearer " + token)}')
print('header = "Content-Type: application/json"')
print(f'data = {q(json.dumps({"prompt": question}))}')
PY
echo
