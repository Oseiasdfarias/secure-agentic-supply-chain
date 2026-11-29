#!/usr/bin/env bash
# Fill empty secrets in .env with random values (never overwrites a value that is already set).
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] || cp .env.example .env
for key in KEYCLOAK_ADMIN_PASSWORD ANALYST_CLIENT_SECRET SUPERVISOR_CLIENT_SECRET; do
  if grep -qE "^${key}=$" .env; then
    value=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
    sed -i "s|^${key}=$|${key}=${value}|" .env
    echo "generated ${key}"
  fi
done
chmod 600 .env  # secrets: readable by the owner only
