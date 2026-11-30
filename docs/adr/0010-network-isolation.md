# ADR 0010 — No route out except one allowlisting egress proxy

- **Status:** accepted · 2026-11-29

## Context
Lab challenge F puts the agent runtimes in private VPC subnets. There, the only way to reach the model or any AWS service is a VPC interface endpoint (`bedrock-runtime`, …) or a NAT gateway. A compromised or manipulated agent (prompt injection) must not be able to send data anywhere it likes.

## Decision
- **One private network with IP masquerading off** (`com.docker.network.bridge.enable_ip_masquerade=false`).
  - Every service is on it: orchestrator, kb-specialist, tools-gateway, Valkey, OpenSearch and Keycloak.
  - They reach each other by name, and their ports are published on **127.0.0.1** for development.
  - Packets they send to the internet are never source-NATed, so nothing gets out. Unlike `internal: true`, published ports still work.
- **One egress proxy** (tinyproxy, deny by default) is the only service also on a normal network.
  - `FilterURLs On`: each allowlist line is an anchored regex on the **whole request**, so the host *and* the port are pinned. Host-only filtering, as first written, let `http://host.docker.internal:<any port>/` through to other projects' services on the host (M6 review, Critical). Two lines remain:
    - `^http://host\.docker\.internal:11435/`, the model endpoint;
    - `^api\.openai\.com:443$`, CONNECT only, so a misconfigured plain-HTTP base URL can't carry the key in clear.
  - It accepts clients from the private subnet only.
  - The services use it through `HTTP(S)_PROXY`, and `NO_PROXY` covers every internal name.
- **No external DNS:** every service on `private` gets `dns: [127.0.0.1]`. Docker's embedded resolver still answers container names, but external lookups fail at once, because DNS is the classic way past a "no route out" design (`<base32 of a CPF>.attacker.tld`). Only the proxy resolves external names.
- **Model endpoint:** the host's Ollama listens on 127.0.0.1 only.
  - A host-network socat relay listens on the **egress** bridge's gateway (`172.31.250.1:11435`) with `range=172.31.250.0/24`.
  - It closes any connection from outside the egress subnet before forwarding a byte, so the private services, and other projects' containers on this host, cannot use it directly. The first version bound to `docker0`, where every container could reach it.
  - This is the local `bedrock-runtime` interface endpoint.
- **Fixed subnets** (`private` 172.31.251.0/24, `egress` 172.31.250.0/24) make those rules writable. The private bridge is named `sasc-private`.
- **Every service runs in a container:**
  - the orchestrator and the kb-specialist got images built like the gateway's;
  - every service drops all capabilities (`cap_drop: ALL`, Keycloak and OpenSearch included) and sets `no-new-privileges`; built images run as non-root; root filesystems are `read_only` except Keycloak's and OpenSearch's, which write their own data (listed as exceptions in the test);
  - memory lives in a named volume;
  - ingestion runs in the kb-specialist container (`make ingest`).
- **Policy as code:**
  - `tests/attacks/test_network_policy.py` parses `compose.yaml` on every CI run: masquerade off; only the proxy on `egress`; ports on 127.0.0.1; `cap_drop`, `read_only` (named exceptions), non-root `USER` and `no-new-privileges`; DNS off; the relay's range; the exact allowlist and `FilterURLs On`; and no override files or profiles that could slip past;
  - `tests/integration/test_network.py` probes from inside the containers.

## Consequences
- **Verified live:**
  - direct requests from the orchestrator, kb-specialist and gateway fail, and external names don't resolve;
  - through the proxy, `example.com`, `api.openai.com.evil.com`, `1.1.1.1`, other host ports (`:4566`, `:8025`, Ollama's `:11434`), plain-HTTP OpenAI, `api.openai.com:8080` and `host.docker.internal:11435@example.com` all get 403;
  - the model endpoint answers 200 through the proxy, OpenAI answers 401 (reached, no key sent), and the relay refuses the app containers directly;
  - the containerized orchestrator answers a stock question, and the containerized ingestion embeds through the proxy.
- **Known gap, closed by an opt-in host rule:** packets to the host's own addresses still arrive, so a host service bound to `0.0.0.0` (a desktop daemon, another project) is reachable from the private network. `sudo make host-firewall` (`scripts/host-firewall.sh`) drops new connections from `sasc-private` to the host while keeping replies, so published ports still work. The tests can't apply a root rule; `test_host_services_are_not_reachable` fails with that instruction when the rule is missing (it isn't persistent across reboots). Applied and verified on the development host. In production, security groups play this part.
- **The proxy filters by destination, not by content.** An allowed host (OpenAI) is still an exfiltration path for whatever the model is sent. That is why pseudonymization happens before the boundary (ADR 0006).
- **On AWS this becomes:** private subnets; interface endpoints for `bedrock-runtime`, `bedrock-agentcore` and `logs`; no NAT, or a NAT behind a firewall allowlist; and security groups that allow 443 within the VPC.
