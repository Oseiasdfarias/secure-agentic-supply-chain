#!/usr/bin/env bash
# Fill empty secrets in .env with random values (never overwrites a value that is already set).
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] || cp .env.example .env
# add keys introduced in .env.example since .env was created (existing values are kept)
while IFS= read -r line; do
  key=${line%%=*}
  [[ -z "$line" || "$line" == \#* || "$line" != *=* ]] && continue
  grep -qE "^${key}=" .env || echo "$line" >> .env
done < .env.example
for key in KEYCLOAK_ADMIN_PASSWORD ANALYST_CLIENT_SECRET SUPERVISOR_CLIENT_SECRET \
           PANEL_CLIENT_SECRET PANEL_ADMIN_CLIENT_SECRET DEMO_ADMIN_PASSWORD DEMO_ANALYST_PASSWORD DEMO_SUPERVISOR_PASSWORD \
           VALKEY_ORCHESTRATOR_PASSWORD VALKEY_GATEWAY_PASSWORD VALKEY_BFF_PASSWORD \
           VALKEY_ERASER_PASSWORD LANGFUSE_ADMIN_PASSWORD LANGFUSE_NEXTAUTH_SECRET LANGFUSE_SALT \
           LANGFUSE_DB_PASSWORD LANGFUSE_CLICKHOUSE_PASSWORD LANGFUSE_MINIO_PASSWORD; do
  if grep -qE "^${key}=$" .env; then
    value=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
    sed -i "s|^${key}=$|${key}=${value}|" .env
    echo "generated ${key}"
  fi
done
for key in VAULT_HMAC_KEY VAULT_AES_KEY; do  # 32 random bytes, base64
  if grep -qE "^${key}=$" .env; then
    value=$(python3 -c "import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())")
    sed -i "s|^${key}=$|${key}=${value}|" .env
    echo "generated ${key}"
  fi
done
gen() {  # gen KEY python-expression: fill KEY once with the expression's value (added if .env predates it)
  grep -qE "^$1=" .env || echo "$1=" >> .env
  if grep -qE "^$1=$" .env; then
    value=$(python3 -c "import secrets, uuid; print($2)")
    sed -i "s|^$1=$|$1=${value}|" .env
    echo "generated $1"
  fi
}
gen PERSON_ASSERTION_KEY "secrets.token_urlsafe(32)"  # the BFF signs who is asking, the orchestrator checks it
gen LITELLM_MASTER_KEY "'sk-' + secrets.token_urlsafe(24)"  # the LiteLLM proxy's key (P11)
gen LANGFUSE_ENCRYPTION_KEY "secrets.token_hex(32)"  # 256-bit, hex, as Langfuse expects
gen LANGFUSE_PUBLIC_KEY "'pk-lf-' + str(uuid.uuid4())"
gen LANGFUSE_SECRET_KEY "'sk-lf-' + str(uuid.uuid4())"
chmod 600 .env  # secrets: readable by the owner only

# Valkey ACL with SHA-256 password hashes (plaintext passwords never reach the ACL file)
hash() { grep -m1 -E "^$1=" .env | cut -d= -f2- | tr -d '\n' | sha256sum | cut -d' ' -f1; }
ORCHESTRATOR_HASH=$(hash VALKEY_ORCHESTRATOR_PASSWORD) GATEWAY_HASH=$(hash VALKEY_GATEWAY_PASSWORD) \
  BFF_HASH=$(hash VALKEY_BFF_PASSWORD) ERASER_HASH=$(hash VALKEY_ERASER_PASSWORD) \
  python3 -c "import os, string, sys; t = string.Template(sys.stdin.read()).substitute(os.environ); \
print(''.join(l for l in t.splitlines(True) if not l.startswith('#')), end='')" \
  < infra/valkey/users.acl.template > infra/valkey/users.acl
chmod 644 infra/valkey/users.acl  # hashes only; readable by the container's valkey user
