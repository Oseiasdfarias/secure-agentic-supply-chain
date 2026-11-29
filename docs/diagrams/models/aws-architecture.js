window.MODEL = {
  "title": "Secure Agentic Supply Chain",
  "subtitle": "AWS target · Amazon Bedrock AgentCore",
  "legend": [],
  "children": [
    {
      "type": "node",
      "id": "users",
      "kind": "icon",
      "title": "Users",
      "sub": "",
      "badge": "",
      "tile": "light",
      "icon": "icons/aws-general-users.png"
    },
    {
      "type": "zone",
      "id": "cf",
      "kind": "group",
      "label": "Amazon CloudFront",
      "children": [
        {
          "type": "node",
          "id": "chat",
          "kind": "icon",
          "title": "Chat",
          "sub": "React SPA",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-network-cloudfront.png"
        },
        {
          "type": "node",
          "id": "site",
          "kind": "icon",
          "title": "S3 bucket",
          "sub": "static site",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-storage-simple-storage-service-s3-bucket.png"
        }
      ]
    },
    {
      "type": "node",
      "id": "api",
      "kind": "icon",
      "title": "API Gateway",
      "sub": "",
      "badge": "",
      "tile": "dark",
      "icon": "icons/aws-network-api-gateway.png"
    },
    {
      "type": "node",
      "id": "bff",
      "kind": "icon",
      "title": "Lambda",
      "sub": "chat BFF",
      "badge": "",
      "tile": "dark",
      "icon": "icons/aws-compute-lambda.png"
    },
    {
      "type": "node",
      "id": "cognito",
      "kind": "icon",
      "title": "Amazon Cognito",
      "sub": "OAuth2 M2M",
      "badge": "B",
      "tile": "dark",
      "icon": "icons/aws-security-cognito.png"
    },
    {
      "type": "zone",
      "id": "vpc",
      "kind": "vpc",
      "label": "VPC",
      "children": [
        {
          "type": "zone",
          "id": "priv",
          "kind": "private",
          "label": "Private subnet",
          "children": [
            {
              "type": "zone",
              "id": "sg",
              "kind": "sg",
              "label": "Security group",
              "children": [
                {
                  "type": "node",
                  "id": "orch",
                  "kind": "icon",
                  "title": "AgentCore Runtime",
                  "sub": "orchestrator",
                  "badge": "C",
                  "tile": "dark",
                  "icon": "icons/aws-ml-bedrock.png"
                },
                {
                  "type": "node",
                  "id": "kbrt",
                  "kind": "icon",
                  "title": "AgentCore Runtime",
                  "sub": "knowledge base",
                  "badge": "",
                  "tile": "dark",
                  "icon": "icons/aws-ml-bedrock.png"
                }
              ]
            },
            {
              "type": "node",
              "id": "vpce",
              "kind": "icon",
              "title": "VPC endpoints",
              "sub": "",
              "badge": "",
              "tile": "dark",
              "icon": "icons/aws-network-endpoint.png"
            }
          ]
        },
        {
          "type": "zone",
          "id": "pub",
          "kind": "public",
          "label": "Public subnet",
          "children": [
            {
              "type": "node",
              "id": "nat",
              "kind": "icon",
              "title": "NAT Gateway",
              "sub": "",
              "badge": "F",
              "tile": "dark",
              "icon": "icons/aws-network-nat-gateway.png"
            }
          ]
        }
      ]
    },
    {
      "type": "zone",
      "id": "bedrock",
      "kind": "group",
      "label": "Amazon Bedrock",
      "children": [
        {
          "type": "node",
          "id": "model",
          "kind": "icon",
          "title": "Foundation model",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        },
        {
          "type": "node",
          "id": "guard",
          "kind": "icon",
          "title": "Guardrails",
          "sub": "PII · content",
          "badge": "A",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        },
        {
          "type": "node",
          "id": "kb",
          "kind": "icon",
          "title": "Knowledge Bases",
          "sub": "",
          "badge": "D",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "agentcore",
      "kind": "group",
      "label": "Bedrock AgentCore",
      "children": [
        {
          "type": "node",
          "id": "gw",
          "kind": "icon",
          "title": "AgentCore Gateway",
          "sub": "MCP tools",
          "badge": "C",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        },
        {
          "type": "node",
          "id": "mem",
          "kind": "icon",
          "title": "AgentCore Memory",
          "sub": "",
          "badge": "E",
          "tile": "dark",
          "icon": "icons/aws-ml-bedrock.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "tools",
      "kind": "group",
      "label": "Tools",
      "children": [
        {
          "type": "node",
          "id": "l_inventory",
          "kind": "icon",
          "title": "inventory-handler",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-compute-lambda.png"
        },
        {
          "type": "node",
          "id": "l_suppliers",
          "kind": "icon",
          "title": "suppliers-handler",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-compute-lambda.png"
        },
        {
          "type": "node",
          "id": "l_quality",
          "kind": "icon",
          "title": "quality-handler",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-compute-lambda.png"
        },
        {
          "type": "node",
          "id": "l_orders",
          "kind": "icon",
          "title": "orders-handler",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-compute-lambda.png"
        }
      ]
    },
    {
      "type": "zone",
      "id": "data",
      "kind": "group",
      "label": "Data",
      "children": [
        {
          "type": "node",
          "id": "d_inventory",
          "kind": "icon",
          "title": "DynamoDB",
          "sub": "inventory",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-database-dynamodb.png"
        },
        {
          "type": "node",
          "id": "d_suppliers",
          "kind": "icon",
          "title": "DynamoDB",
          "sub": "suppliers",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-database-dynamodb.png"
        },
        {
          "type": "node",
          "id": "d_quality",
          "kind": "icon",
          "title": "DynamoDB",
          "sub": "quality",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-database-dynamodb.png"
        },
        {
          "type": "node",
          "id": "d_orders",
          "kind": "icon",
          "title": "DynamoDB",
          "sub": "orders",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-database-dynamodb.png"
        }
      ]
    },
    {
      "type": "node",
      "id": "aoss",
      "kind": "icon",
      "title": "OpenSearch Serverless",
      "sub": "vector index",
      "badge": "",
      "tile": "dark",
      "icon": "icons/aws-analytics-amazon-opensearch-service.png"
    },
    {
      "type": "node",
      "id": "docs",
      "kind": "icon",
      "title": "S3 bucket",
      "sub": "knowledge docs",
      "badge": "",
      "tile": "dark",
      "icon": "icons/aws-storage-simple-storage-service-s3-bucket.png"
    },
    {
      "type": "zone",
      "id": "privacy",
      "kind": "group",
      "label": "Privacy",
      "children": [
        {
          "type": "node",
          "id": "vault",
          "kind": "icon",
          "title": "ElastiCache for Valkey",
          "sub": "pseudonym vault",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-database-elasticache-for-redis.png"
        },
        {
          "type": "node",
          "id": "kms",
          "kind": "icon",
          "title": "AWS KMS",
          "sub": "",
          "badge": "",
          "tile": "dark",
          "icon": "icons/aws-security-key-management-service.png"
        }
      ]
    },
    {
      "type": "node",
      "id": "logs",
      "kind": "icon",
      "title": "CloudWatch Logs",
      "sub": "anonymized",
      "badge": "",
      "tile": "dark",
      "icon": "icons/aws-management-cloudwatch-logs.png"
    }
  ],
  "edges": [
    {
      "src": "users",
      "dst": "chat",
      "label": "Access chat",
      "style": ""
    },
    {
      "src": "chat",
      "dst": "site",
      "label": "",
      "style": ""
    },
    {
      "src": "chat",
      "dst": "api",
      "label": "POST /chat",
      "style": ""
    },
    {
      "src": "api",
      "dst": "bff",
      "label": "",
      "style": ""
    },
    {
      "src": "bff",
      "dst": "cognito",
      "label": "OAuth token",
      "style": "dashed"
    },
    {
      "src": "bff",
      "dst": "orch",
      "label": "JWT",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "guard",
      "label": "PII / content filtering",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "model",
      "label": "",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "gw",
      "label": "MCP tools",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "mem",
      "label": "",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "kbrt",
      "label": "A2A",
      "style": ""
    },
    {
      "src": "kbrt",
      "dst": "kb",
      "label": "",
      "style": ""
    },
    {
      "src": "kb",
      "dst": "aoss",
      "label": "Vector search",
      "style": ""
    },
    {
      "src": "docs",
      "dst": "kb",
      "label": "",
      "style": ""
    },
    {
      "src": "gw",
      "dst": "l_inventory",
      "label": "",
      "style": ""
    },
    {
      "src": "gw",
      "dst": "l_suppliers",
      "label": "",
      "style": ""
    },
    {
      "src": "gw",
      "dst": "l_quality",
      "label": "",
      "style": ""
    },
    {
      "src": "gw",
      "dst": "l_orders",
      "label": "",
      "style": ""
    },
    {
      "src": "l_inventory",
      "dst": "d_inventory",
      "label": "",
      "style": ""
    },
    {
      "src": "l_suppliers",
      "dst": "d_suppliers",
      "label": "",
      "style": ""
    },
    {
      "src": "l_quality",
      "dst": "d_quality",
      "label": "",
      "style": ""
    },
    {
      "src": "l_orders",
      "dst": "d_orders",
      "label": "",
      "style": ""
    },
    {
      "src": "gw",
      "dst": "vault",
      "label": "resolve pseudonyms",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "vault",
      "label": "write-only",
      "style": ""
    },
    {
      "src": "vault",
      "dst": "kms",
      "label": "",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "logs",
      "label": "",
      "style": ""
    },
    {
      "src": "orch",
      "dst": "nat",
      "label": "egress",
      "style": "danger dashed"
    }
  ]
};
