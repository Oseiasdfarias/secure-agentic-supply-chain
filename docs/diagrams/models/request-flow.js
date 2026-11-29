window.MODEL = {
  "title": "Request flow",
  "subtitle": "the security layers every request crosses",
  "legend": [],
  "children": [
    {
      "type": "node",
      "id": "user",
      "kind": "icon",
      "title": "user",
      "sub": "",
      "badge": "",
      "tile": "light",
      "icon": "icons/onprem-client-user.png"
    },
    {
      "type": "node",
      "id": "bff",
      "kind": "icon",
      "title": "bff",
      "sub": "",
      "badge": "",
      "tile": "light",
      "icon": "icons/programming-framework-fastapi.png"
    },
    {
      "type": "zone",
      "id": "orchz",
      "kind": "semi",
      "label": "orchestrator · semi-trusted",
      "children": [
        {
          "type": "zone",
          "id": "layers",
          "kind": "sg",
          "label": "security layers",
          "children": [
            {
              "type": "node",
              "id": "jwt",
              "kind": "control",
              "title": "1 · JWT verify",
              "sub": "issuer · client · scope",
              "badge": "",
              "tile": "dark",
              "icon": ""
            },
            {
              "type": "node",
              "id": "inp",
              "kind": "control",
              "title": "2 · input guardrail",
              "sub": "words · injection · content",
              "badge": "",
              "tile": "dark",
              "icon": ""
            },
            {
              "type": "node",
              "id": "pii",
              "kind": "control",
              "title": "3 · PII → pseudonyms",
              "sub": "CPF → <CPF_1>",
              "badge": "",
              "tile": "dark",
              "icon": ""
            },
            {
              "type": "node",
              "id": "out",
              "kind": "control",
              "title": "8 · output guardrail",
              "sub": "residual PII · regex · words",
              "badge": "",
              "tile": "dark",
              "icon": ""
            }
          ]
        },
        {
          "type": "node",
          "id": "mread",
          "kind": "step",
          "title": "4 · memory read",
          "sub": "pseudonymized",
          "badge": "",
          "tile": "dark",
          "icon": ""
        },
        {
          "type": "node",
          "id": "dispatch",
          "kind": "step",
          "title": "6 · orchestrator dispatch",
          "sub": "tool / A2A allowlist",
          "badge": "",
          "tile": "dark",
          "icon": ""
        },
        {
          "type": "node",
          "id": "mwrite",
          "kind": "step",
          "title": "9 · memory write",
          "sub": "pseudonymized",
          "badge": "",
          "tile": "dark",
          "icon": ""
        },
        {
          "type": "node",
          "id": "answer",
          "kind": "step",
          "title": "10 · answer + security trace",
          "sub": "→ bff (SSE)",
          "badge": "",
          "tile": "dark",
          "icon": ""
        }
      ]
    },
    {
      "type": "zone",
      "id": "llmz",
      "kind": "untrusted",
      "label": "untrusted: LLM",
      "children": [
        {
          "type": "node",
          "id": "llm",
          "kind": "icon",
          "title": "5 · LLM",
          "sub": "Ollama or external",
          "badge": "",
          "tile": "light",
          "icon": "icons/brand-openai.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "trusted",
      "kind": "trusted",
      "label": "trusted: real PII",
      "children": [
        {
          "type": "node",
          "id": "tools",
          "kind": "icon",
          "title": "6a · tools-gateway",
          "sub": "scope per tool",
          "badge": "",
          "tile": "light",
          "icon": "icons/brand-mcp.png"
        },
        {
          "type": "node",
          "id": "vault",
          "kind": "icon",
          "title": "vault",
          "sub": "",
          "badge": "",
          "tile": "light",
          "icon": "icons/brand-valkey.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "content",
      "kind": "untrusted",
      "label": "untrusted content",
      "children": [
        {
          "type": "node",
          "id": "kb",
          "kind": "icon",
          "title": "7 · kb-specialist",
          "sub": "A2A",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        },
        {
          "type": "node",
          "id": "search",
          "kind": "icon",
          "title": "OpenSearch",
          "sub": "",
          "badge": "",
          "tile": "light",
          "icon": "icons/brand-opensearch.png"
        }
      ]
    }
  ],
  "edges": [
    {
      "src": "user",
      "dst": "bff",
      "label": "",
      "style": ""
    },
    {
      "src": "bff",
      "dst": "jwt",
      "label": "",
      "style": ""
    },
    {
      "src": "jwt",
      "dst": "inp",
      "label": "",
      "style": ""
    },
    {
      "src": "inp",
      "dst": "pii",
      "label": "",
      "style": ""
    },
    {
      "src": "pii",
      "dst": "mread",
      "label": "",
      "style": ""
    },
    {
      "src": "mread",
      "dst": "llm",
      "label": "pseudonymized text only",
      "style": "danger"
    },
    {
      "src": "llm",
      "dst": "dispatch",
      "label": "tool / A2A request",
      "style": ""
    },
    {
      "src": "dispatch",
      "dst": "tools",
      "label": "MCP + JWT",
      "style": ""
    },
    {
      "src": "tools",
      "dst": "vault",
      "label": "resolve",
      "style": ""
    },
    {
      "src": "dispatch",
      "dst": "kb",
      "label": "A2A",
      "style": ""
    },
    {
      "src": "search",
      "dst": "kb",
      "label": "untrusted content",
      "style": "warn dashed"
    },
    {
      "src": "tools",
      "dst": "pii",
      "label": "re-pseudonymized result",
      "style": "back"
    },
    {
      "src": "kb",
      "dst": "pii",
      "label": "re-pseudonymized result",
      "style": "warn back"
    },
    {
      "src": "llm",
      "dst": "out",
      "label": "final answer",
      "style": ""
    },
    {
      "src": "out",
      "dst": "mwrite",
      "label": "",
      "style": ""
    },
    {
      "src": "mwrite",
      "dst": "answer",
      "label": "",
      "style": ""
    }
  ]
};
