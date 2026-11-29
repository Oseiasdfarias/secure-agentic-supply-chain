"""AWS target architecture (mirrors the AWS Agentic AI lab)."""

from __future__ import annotations

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.analytics import AmazonOpensearchService
from diagrams.aws.compute import Lambda
from diagrams.aws.database import ElasticacheForRedis
from diagrams.aws.management import CloudwatchLogs
from diagrams.aws.ml import Bedrock
from diagrams.aws.network import APIGateway, CloudFront, Endpoint, NATGateway
from diagrams.aws.security import KMS, Cognito
from diagrams.aws.storage import SimpleStorageServiceS3Bucket
from diagrams.onprem.client import Users

from diagrams_src._common import GRAPH_ATTR, brand

NAME = "aws-architecture"


def render(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    with Diagram(
        "Secure Agentic Supply Chain — AWS target (Amazon Bedrock AgentCore)",
        filename=str(out_dir / NAME),
        show=False,
        outformat="png",
        direction="LR",
        graph_attr=GRAPH_ATTR,
    ):
        users = Users("users")
        cdn = CloudFront("CloudFront")
        site = SimpleStorageServiceS3Bucket("S3\nweb (React)")
        api = APIGateway("API Gateway")
        bff = Lambda("bff\nLambda")
        cognito = Cognito("Cognito\nM2M client + scopes")

        with Cluster("Amazon Bedrock"):
            model = Bedrock("model +\nGuardrails")
            kbase = Bedrock("Knowledge Base")

        with Cluster("AgentCore"):
            gateway = brand("agentcore", "AgentCore Gateway\nMCP")
            memory = brand("agentcore", "AgentCore Memory")

        with Cluster("VPC"):
            with Cluster("private subnets"):
                orchestrator = brand("agentcore", "orchestrator\nRuntime")
                kb = brand("agentcore", "kb_specialist\nRuntime (A2A)")
            endpoints = Endpoint("VPC endpoints")
            with Cluster("public subnet"):
                nat = NATGateway("NAT Gateway")

        tools = Lambda("tool Lambdas\ninventory · suppliers\nquality · orders")
        aoss = AmazonOpensearchService("OpenSearch\nServerless")
        vault = ElasticacheForRedis("ElastiCache\nfor Valkey (vault)")
        kms = KMS("KMS")
        logs = CloudwatchLogs("CloudWatch Logs\n(anonymized)")

        users >> cdn >> site
        cdn >> api >> bff
        bff >> Edge(labeldistance="3.5", labelangle="25", taillabel="client credentials") >> cognito
        bff >> Edge(labeldistance="3.5", labelangle="25", taillabel="JWT") >> orchestrator
        orchestrator >> endpoints
        kb >> endpoints
        endpoints >> model
        endpoints >> gateway >> tools
        endpoints >> memory
        orchestrator >> Edge(labeldistance="3.5", labelangle="25", taillabel="A2A") >> kb
        kb >> kbase >> aoss
        tools >> vault
        vault >> kms
        orchestrator >> logs
        orchestrator >> Edge(style="dashed", label="egress") >> nat
    return out_dir / f"{NAME}.png"
