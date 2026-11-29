window.MODEL = {
  "title": "Secure Agentic Supply Chain",
  "subtitle": "local · Docker Compose",
  "legend": [],
  "children": [
    {
      "type": "node",
      "id": "users",
      "kind": "icon",
      "title": "analyst / supervisor",
      "sub": "",
      "badge": "",
      "tile": "light",
      "icon": "icons/onprem-client-users.png"
    },
    {
      "type": "zone",
      "id": "compose",
      "kind": "vpc",
      "label": "docker-compose",
      "children": [
        {
          "type": "zone",
          "id": "front",
          "kind": "group",
          "label": "frontend net",
          "children": [
            {
              "type": "node",
              "id": "web",
              "kind": "icon",
              "title": "web",
              "sub": "React + Vite",
              "badge": "",
              "tile": "light",
              "icon": "icons/programming-framework-react.png"
            },
            {
              "type": "node",
              "id": "bff",
              "kind": "icon",
              "title": "bff",
              "sub": "FastAPI · SSE",
              "badge": "",
              "tile": "light",
              "icon": "icons/programming-framework-fastapi.png"
            }
          ]
        },
        {
          "type": "zone",
          "id": "identity",
          "kind": "group",
          "label": "identity",
          "children": [
            {
              "type": "node",
              "id": "keycloak",
              "kind": "icon",
              "title": "Keycloak",
              "sub": "OAuth2 M2M",
              "badge": "B",
              "tile": "light",
              "icon": "icons/brand-keycloak.png"
            }
          ]
        },
        {
          "type": "zone",
          "id": "agents",
          "kind": "private",
          "label": "agents net (internal)",
          "children": [
            {
              "type": "zone",
              "id": "layers",
              "kind": "sg",
              "label": "security layers",
              "children": [
                {
                  "type": "node",
                  "id": "orch",
                  "kind": "icon",
                  "title": "orchestrator",
                  "sub": "Strands + AgentCore SDK",
                  "badge": "C",
                  "tile": "dark",
                  "icon": "icons/aws-ml-bedrock.png"
                }
              ]
            },
            {
              "type": "node",
              "id": "kb",
              "kind": "icon",
              "title": "kb-specialist",
              "sub": "A2A :9000",
              "badge": "D",
              "tile": "dark",
              "icon": "icons/aws-ml-bedrock.png"
            },
            {
              "type": "node",
              "id": "tools",
              "kind": "icon",
              "title": "tools-gateway",
              "sub": "MCP /mcp",
              "badge": "C",
              "tile": "light",
              "icon": "icons/brand-mcp.png"
            }
          ]
        },
        {
          "type": "zone",
          "id": "datanet",
          "kind": "private",
          "label": "data net (internal)",
          "children": [
            {
              "type": "node",
              "id": "vault",
              "kind": "icon",
              "title": "vault",
              "sub": "Valkey · TTL · AES-GCM",
              "badge": "",
              "tile": "light",
              "icon": "icons/brand-valkey.png"
            },
            {
              "type": "node",
              "id": "memory",
              "kind": "icon",
              "title": "memory",
              "sub": "AgentCore-like API",
              "badge": "E",
              "tile": "light",
              "icon": "icons/generic-storage-storage.png"
            },
            {
              "type": "node",
              "id": "search",
              "kind": "icon",
              "title": "OpenSearch",
              "sub": "k-NN index",
              "badge": "D",
              "tile": "light",
              "icon": "icons/brand-opensearch.png"
            },
            {
              "type": "node",
              "id": "ingest",
              "kind": "icon",
              "title": "ingest",
              "sub": "chunk + embed",
              "badge": "",
              "tile": "light",
              "icon": "icons/programming-language-python.png"
            }
          ]
        },
        {
          "type": "zone",
          "id": "egressz",
          "kind": "public",
          "label": "egress",
          "children": [
            {
              "type": "node",
              "id": "egress",
              "kind": "icon",
              "title": "egress-proxy",
              "sub": "allowlist",
              "badge": "F",
              "tile": "light",
              "icon": "icons/onprem-network-envoy.png"
            }
          ]
        }
      ]
    },
    {
      "type": "node",
      "id": "ollama",
      "kind": "icon",
      "title": "Ollama",
      "sub": "host · default LLM",
      "badge": "",
      "tile": "light",
      "icon": "icons/brand-ollama.png"
    },
    {
      "type": "node",
      "id": "openai",
      "kind": "icon",
      "title": "OpenAI API",
      "sub": "demos only",
      "badge": "",
      "tile": "light",
      "icon": "icons/brand-openai.png"
    }
  ],
  "edges": [
    {
      "src": "users",
      "dst": "web",
      "label": "Access chat",
      "style": ""
    },
    {
      "src": "web",
      "dst": "bff",
      "label": "",
      "style": ""
    },
    {
      "src": "bff",
      "dst": "keycloak",
      "label": "client credentials",
      "style": "dashed"
    },
    {
      "src": "bff",
      "dst": "orch",
      "label": "JWT",
      "style": ""
    },
    {
      "src": "bff",
      "dst": "vault",
      "label": "reveal (supervisor)",
      "style": "dashed"
    },
    {
      "src": "orch",
      "dst": "tools",
      "label": "MCP + JWT scope",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "kb",
      "label": "A2A",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "memory",
      "label": "pseudonymized events",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "vault",
      "label": "pii-writer (write-only)",
      "style": ""
    },
    {
      "src": "tools",
      "dst": "vault",
      "label": "resolve pseudonyms",
      "style": ""
    },
    {
      "src": "kb",
      "dst": "search",
      "label": "vector search",
      "style": ""
    },
    {
      "src": "ingest",
      "dst": "search",
      "label": "",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "ollama",
      "label": "LLM (local)",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "egress",
      "label": "pseudonymized text only",
      "style": "danger"
    },
    {
      "src": "egress",
      "dst": "openai",
      "label": "api.openai.com only",
      "style": "danger"
    }
  ]
};
