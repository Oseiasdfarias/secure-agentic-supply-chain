#!/usr/bin/env bash
# Print an access token for a persona via OAuth2 client credentials.
# usage: scripts/token.sh analyst|supervisor
set -euo pipefail
cd "$(dirname "$0")/.."
persona=${1:?usage: scripts/token.sh analyst|supervisor}
set -a; source .env; set +a
case "$persona" in
  analyst) secret=$ANALYST_CLIENT_SECRET ;;
  supervisor) secret=$SUPERVISOR_CLIENT_SECRET ;;
  *) echo "unknown persona: $persona" >&2; exit 2 ;;
esac
issuer=${KEYCLOAK_ISSUER:-http://localhost:8180/realms/supplychain}
curl -sf -X POST "$issuer/protocol/openid-connect/token" \
  -d grant_type=client_credentials -d "client_id=${persona}-client" --data-urlencode "client_secret=${secret}" \
  | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])"
