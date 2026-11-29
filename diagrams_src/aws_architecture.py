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
from diagrams.aws.storage import SimpleStorageServiceS3Bucket

from diagrams_src._common import DANGER, badge, brand, diagram, edge, light, zone

NAME = "aws-architecture"


def render(out_dir: Path, fmt: str = "png") -> Path:
    with diagram("Secure Agentic Supply Chain — AWS target (Amazon Bedrock AgentCore)", out_dir, NAME, fmt=fmt):
        users = light(Users, "Users")

        with zone("Amazon CloudFront", "group"):
            cdn = CloudFront("Chat (React)")
            site = SimpleStorageServiceS3Bucket("S3 bucket")

        api = APIGateway("Amazon API Gateway")
        bff = Lambda("Lambda function\n(chat BFF)")
        cognito = Cognito("Amazon Cognito\n(OAuth2 M2M)" + badge("B"))

        with zone("VPC", "vpc"):
            with zone("Private subnet", "private"):
                with zone("Security group", "sg"):
                    orchestrator = brand("agentcore", "AgentCore Runtime\n(orchestrator)" + badge("C"))
                    kb_agent = brand("agentcore", "AgentCore Runtime\n(knowledge base)")
                endpoints = Endpoint("VPC endpoints")
            with zone("Public subnet", "public"):
                nat = NATGateway("NAT Gateway" + badge("F"))

        model = Bedrock("Amazon Bedrock\n(model)")
        guardrails = Bedrock("Amazon Bedrock\nGuardrails" + badge("A"))
        memory = brand("agentcore", "AgentCore Memory" + badge("E"))
        gateway = brand("agentcore", "AgentCore Gateway\n(MCP tools)" + badge("C"))
        kb = Bedrock("Amazon Bedrock\nKnowledge Bases" + badge("D"))
        aoss = AmazonOpensearchService("Amazon OpenSearch\nServerless")
        docs = SimpleStorageServiceS3Bucket("S3 bucket\n(knowledge docs)")

        tools = []
        for name in ("inventory", "suppliers", "quality", "orders"):
            fn = Lambda(f"Lambda function\n({name}-handler)")
            fn >> Dynamodb(f"Amazon DynamoDB\n({name})")
            tools.append(fn)

        vault = ElasticacheForRedis("ElastiCache for Valkey\n(pseudonym vault)")
        kms = KMS("AWS KMS")
        logs = CloudwatchLogs("CloudWatch Logs\n(anonymized)")

        users >> edge("Access chat") >> cdn
        cdn - site
        cdn >> edge("POST /chat") >> api
        api >> bff
        bff >> edge("OAuth token", dashed=True) >> cognito
        bff >> edge("JWT") >> orchestrator
        orchestrator >> edge("PII / content filtering") >> guardrails
        orchestrator >> model
        orchestrator >> edge("MCP tools") >> gateway
        for fn in tools:
            gateway >> fn
        orchestrator >> memory
        orchestrator >> edge("Agent to agent (A2A)") >> kb_agent
        kb_agent >> kb
        kb >> edge("Vector search") >> aoss
        kb << docs
        gateway >> edge("resolve pseudonyms") >> vault
        vault >> kms
        orchestrator >> edge("pii-writer (write-only)") >> vault
        orchestrator >> logs
        orchestrator - endpoints
        orchestrator >> edge("egress", DANGER, dashed=True) >> nat
    return out_dir / f"{NAME}.{fmt}"
