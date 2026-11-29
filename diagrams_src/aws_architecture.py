"""AWS target architecture, laid out like the AWS Agentic AI lab diagram."""

from __future__ import annotations

from pathlib import Path

from diagrams.aws.analytics import AmazonOpensearchService
from diagrams.aws.compute import Lambda
from diagrams.aws.database import Dynamodb, ElasticacheForRedis
from diagrams.aws.general import Users
from diagrams.aws.management import CloudwatchLogs
from diagrams.aws.ml import Bedrock
from diagrams.aws.network import APIGateway, CloudFront, Endpoint, NATGateway
from diagrams.aws.security import KMS, Cognito
from diagrams.aws.storage import SimpleStorageServiceS3Bucket as S3

from diagrams_src import render_html
from diagrams_src.icons import aws, brand
from diagrams_src.model import Diagram, Edge as E, Zone as Z

TOOLS = ("inventory", "suppliers", "quality", "orders")

DIAGRAM = Diagram(
    name="aws-architecture",
    title="Secure Agentic Supply Chain",
    subtitle="AWS target · Amazon Bedrock AgentCore",
    children=(
        aws("users", Users, "Users", tile="light"),
        Z("cf", "group", "Amazon CloudFront", (aws("chat", CloudFront, "Chat", "React SPA"), aws("site", S3, "S3 bucket", "static site"))),
        aws("api", APIGateway, "API Gateway"),
        aws("bff", Lambda, "Lambda", "chat BFF"),
        aws("cognito", Cognito, "Amazon Cognito", "OAuth2 M2M", "B"),
        Z("vpc", "vpc", "VPC", (
            Z("priv", "private", "Private subnet", (
                Z("sg", "sg", "Security group", (
                    brand("orch", "agentcore", "AgentCore Runtime", "orchestrator", "C"),
                    brand("kbrt", "agentcore", "AgentCore Runtime", "knowledge base"),
                )),
                aws("vpce", Endpoint, "VPC endpoints"),
            )),
            Z("pub", "public", "Public subnet", (aws("nat", NATGateway, "NAT Gateway", badge="F"),)),
        )),
        Z("bedrock", "group", "Amazon Bedrock", (
            aws("model", Bedrock, "Foundation model"),
            aws("guard", Bedrock, "Guardrails", "PII · content", "A"),
            aws("kb", Bedrock, "Knowledge Bases", badge="D"),
        )),
        Z("agentcore", "group", "Bedrock AgentCore", (
            brand("gw", "agentcore", "AgentCore Gateway", "MCP tools", "C"),
            brand("mem", "agentcore", "AgentCore Memory", badge="E"),
        )),
        Z("tools", "group", "Tools", tuple(aws(f"l_{t}", Lambda, f"{t}-handler") for t in TOOLS)),
        Z("data", "group", "Data", tuple(aws(f"d_{t}", Dynamodb, "DynamoDB", t) for t in TOOLS)),
        aws("aoss", AmazonOpensearchService, "OpenSearch Serverless", "vector index"),
        aws("docs", S3, "S3 bucket", "knowledge docs"),
        Z("privacy", "group", "Privacy", (
            aws("vault", ElasticacheForRedis, "ElastiCache for Valkey", "pseudonym vault"),
            aws("kms", KMS, "AWS KMS"),
        )),
        aws("logs", CloudwatchLogs, "CloudWatch Logs", "anonymized"),
    ),
    edges=(
        E("users", "chat", "Access chat"), E("chat", "site"), E("chat", "api", "POST /chat"), E("api", "bff"),
        E("bff", "cognito", "OAuth token", "dashed"), E("bff", "orch", "JWT"),
        E("orch", "guard", "PII / content filtering"), E("orch", "model"), E("orch", "gw", "MCP tools"),
        E("orch", "mem"), E("orch", "kbrt", "A2A"), E("kbrt", "kb"), E("kb", "aoss", "Vector search"),
        E("docs", "kb"),
        *(E("gw", f"l_{t}") for t in TOOLS), *(E(f"l_{t}", f"d_{t}") for t in TOOLS),
        E("gw", "vault", "resolve pseudonyms"), E("orch", "vault", "write-only"), E("vault", "kms"),
        E("orch", "logs"), E("orch", "nat", "egress", "danger dashed"),
    ),
)


def render(out_dir: Path) -> Path:
    return render_html.render(DIAGRAM, out_dir)
