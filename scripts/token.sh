#!/usr/bin/env bash
# Print an access token for a persona via OAuth2 client credentials.
# usage: scripts/token.sh analyst|supervisor
# .env is read as data (never executed); the secret goes to curl on stdin (never on the command line).
set -euo pipefail
cd "$(dirname "$0")/.."
persona=${1:?usage: scripts/token.sh analyst|supervisor}

env_value() {  # value of KEY in .env, without executing the file
  grep -m1 -E "^$1=" .env | cut -d= -f2-
}

case "$persona" in
  analyst) secret=$(env_value ANALYST_CLIENT_SECRET) ;;
  supervisor) secret=$(env_value SUPERVISOR_CLIENT_SECRET) ;;
  *) echo "unknown persona: $persona" >&2; exit 2 ;;
esac
issuer=$(env_value KEYCLOAK_ISSUER)
issuer=${issuer:-http://localhost:8180/realms/supplychain}

printf 'data = "grant_type=client_credentials"\ndata = "client_id=%s-client"\ndata-urlencode = "client_secret=%s"\n' \
    "$persona" "$secret" \
  | curl -sf -X POST "$issuer/protocol/openid-connect/token" -K - \
  | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])"
