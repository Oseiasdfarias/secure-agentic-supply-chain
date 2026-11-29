window.MODEL = {
  "title": "Trust zones",
  "subtitle": "where real personal data may exist",
  "legend": [],
  "children": [
    {
      "type": "zone",
      "id": "untrusted",
      "kind": "untrusted",
      "label": "untrusted",
      "children": [
        {
          "type": "node",
          "id": "user_input",
          "kind": "icon",
          "title": "user input",
          "sub": "",
          "badge": "",
          "tile": "light",
          "icon": "icons/onprem-client-user.png"
        },
        {
          "type": "node",
          "id": "docs",
          "kind": "icon",
          "title": "RAG documents",
          "sub": "may be poisoned",
          "badge": "",
          "tile": "light",
          "icon": "icons/programming-flowchart-document.png"
        },
        {
          "type": "node",
          "id": "llm",
          "kind": "icon",
          "title": "LLM",
          "sub": "Ollama or external",
          "badge": "",
          "tile": "light",
          "icon": "icons/brand-openai.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "semi",
      "kind": "semi",
      "label": "semi-trusted · pseudonyms only after step 3",
      "children": [
        {
          "type": "node",
          "id": "orch",
          "kind": "icon",
          "title": "orchestrator",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        },
        {
          "type": "node",
          "id": "kb",
          "kind": "icon",
          "title": "kb-specialist",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        },
        {
          "type": "node",
          "id": "memory",
          "kind": "icon",
          "title": "memory",
          "sub": "",
          "badge": "",
          "tile": "light",
          "icon": "icons/generic-storage-storage.png"
        },
        {
          "type": "node",
          "id": "logs",
          "kind": "icon",
          "title": "logs",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-management-cloudwatch-logs.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "trusted",
      "kind": "trusted",
      "label": "trusted · real PII",
      "children": [
        {
          "type": "node",
          "id": "bff",
          "kind": "icon",
          "title": "bff",
          "sub": "reveal",
          "badge": "",
          "tile": "light",
          "icon": "icons/programming-framework-fastapi.png"
        },
        {
          "type": "node",
          "id": "tools",
          "kind": "icon",
          "title": "tools-gateway",
          "sub": "",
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
        },
        {
          "type": "node",
          "id": "data",
          "kind": "icon",
          "title": "business data",
          "sub": "",
          "badge": "",
          "tile": "light",
          "icon": "icons/generic-storage-storage.png"
        }
      ]
    }
  ],
  "edges": [
    {
      "src": "user_input",
      "dst": "orch",
      "label": "raw text: real PII until step 3",
      "style": "danger"
    },
    {
      "src": "docs",
      "dst": "kb",
      "label": "untrusted content",
      "style": "warn dashed"
    },
    {
      "src": "orch",
      "dst": "llm",
      "label": "pseudonym <CPF_1>",
      "style": "danger"
    },
    {
      "src": "orch",
      "dst": "memory",
      "label": "pseudonym <CPF_1>",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "logs",
      "label": "anonymized",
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
      "dst": "vault",
      "label": "pii-writer (write-only)",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "tools",
      "label": "pseudonym <CPF_1>",
      "style": ""
    },
    {
      "src": "tools",
      "dst": "orch",
      "label": "pseudonymized result",
      "style": "back"
    },
    {
      "src": "tools",
      "dst": "data",
      "label": "real value",
      "style": ""
    },
    {
      "src": "tools",
      "dst": "vault",
      "label": "real value (AES-GCM)",
      "style": ""
    },
    {
      "src": "bff",
      "dst": "vault",
      "label": "real value · supervisor only",
      "style": "dashed"
    }
  ]
};
