"""The AWS network and guardrail as code (P10, ADR 0025), checked on every CI run like compose.yaml.

The endpoint allowlist lives in policy/network-aws.yaml, which Terraform reads; the guardrail is built from
policy/guardrail.yaml, the file the local pipeline enforces. These tests pin both, and scan the Terraform
for anything that would open a route out. `make iac-check` runs `terraform validate` on top.
"""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TF_DIR = ROOT / "infra/terraform"
TF = {p.name: p.read_text() for p in sorted(TF_DIR.glob("*.tf"))}
ALL_TF = "\n".join(TF.values())
NETWORK = yaml.safe_load((ROOT / "policy/network-aws.yaml").read_text())

# the AWS APIs the agents call, and nothing else (deploy guide, step 1)
EXPECTED_INTERFACE = {
    "bedrock-runtime",
    "bedrock-agentcore",
    "ecr.api",
    "ecr.dkr",
    "logs",
    "sts",
    "secretsmanager",
}


def test_the_endpoint_allowlist_is_exactly_the_reviewed_one():
    assert set(NETWORK["interfaceEndpoints"]) == EXPECTED_INTERFACE
    assert NETWORK["gatewayEndpoints"] == ["s3", "dynamodb"]  # ECR layers; approvals and claims (P15, P16)
    assert NETWORK["endpointIngress"] == {"port": 443, "from": "runtimes"}


def test_terraform_reads_the_policy_files_instead_of_copying_them():
    assert 'file("${path.module}/../../policy/network-aws.yaml")' in TF["network.tf"]
    assert 'file("${path.module}/../../policy/guardrail.yaml")' in TF["guardrail.tf"]


@pytest.mark.parametrize(
    "forbidden",
    [
        "aws_internet_gateway",
        "aws_egress_only_internet_gateway",
        "aws_nat_gateway",
        "aws_eip",
        "0.0.0.0/0",
        "::/0",
        "map_public_ip_on_launch = true",
        "associate_public_ip_address",
        "cidr_ipv4",  # rules reference security groups or prefix lists, never address ranges
    ],
)
def test_no_route_out(forbidden):
    assert forbidden not in ALL_TF


def test_interface_endpoints_resolve_privately_and_admit_the_runtimes_only():
    endpoint = TF["network.tf"].split('resource "aws_vpc_endpoint" "interface"')[1].split("\n}\n")[0]
    assert "private_dns_enabled = true" in endpoint
    assert "security_group_ids  = [aws_security_group.endpoints.id]" in endpoint
    ingress = re.findall(r'resource "aws_vpc_security_group_ingress_rule" "(\w+)"', ALL_TF)
    assert ingress == ["endpoints_from_runtimes"]
    assert "referenced_security_group_id = aws_security_group.runtimes.id" in TF["network.tf"]


def test_runtimes_egress_goes_to_the_endpoints_and_s3_only():
    egress = re.findall(r'resource "aws_vpc_security_group_egress_rule" "(\w+)"', ALL_TF)
    assert sorted(egress) == ["runtimes_to_dynamodb", "runtimes_to_endpoints", "runtimes_to_s3"]
    for inline_rule in ("ingress {", "egress {"):  # rules are separate resources, so the tests see them
        assert inline_rule not in ALL_TF


def test_the_runtime_role_has_no_wildcard_action_and_one_wildcard_resource():
    runtime = TF["runtime.tf"]
    assert not re.search(r'actions\s*=\s*\[[^\]]*"\*"', runtime)
    assert not re.search(r'"bedrock:\*"|"ecr:\*"|"logs:\*"', runtime)
    # ecr:GetAuthorizationToken has no resource-level permission; it is the only "*" resource
    assert runtime.count('resources = ["*"]') == 1
    assert "ecr:GetAuthorizationToken" in runtime.split('resources = ["*"]')[0].rsplit("statement", 1)[1]


def test_personas_have_the_scopes_of_keycloak():
    identity = TF["identity.tf"]
    assert 'analyst    = ["supplychain/read"]' in identity
    assert 'supervisor = ["supplychain/read", "supplychain/write"]' in identity
    assert 'allowed_oauth_flows                  = ["client_credentials"]' in identity


STATE_TABLES = {"approvals": "approval_id", "reorder_requests": "approval_id", "task_claims": "resource"}


def _table(name: str) -> str:
    return TF["state.tf"].split(f'resource "aws_dynamodb_table" "{name}"')[1].split("\n}\n")[0]


@pytest.mark.parametrize(("name", "key"), STATE_TABLES.items())
def test_state_tables_are_encrypted_with_pitr_and_ttl(name, key):
    """P15, P16 (ADR 0027, 0028): the approval record, its order and the task claims, kept in DynamoDB."""
    table = _table(name)
    assert f'hash_key     = "{key}"' in table
    assert 'billing_mode = "PAY_PER_REQUEST"' in table
    assert re.search(r"server_side_encryption \{\s*enabled = true", table)
    assert re.search(r"point_in_time_recovery \{\s*enabled = true", table)
    has_ttl = bool(re.search(r'ttl \{\s*attribute_name = "expires_at"\s*enabled\s*= true', table))
    # an approval expires (pending: with the action; decided: after a year); an order and a claim stay,
    # a claim because its fencing token must outlive every lease
    assert has_ttl is (name == "approvals")


def _statement(sid: str) -> str:
    return re.split(rf'sid\s*=\s*"{sid}"', TF["runtime.tf"])[1].split("\n  }\n")[0]


def _attached(policy: str) -> str:
    return TF["runtime.tf"].split(f'resource "aws_iam_role_policy" "{policy}"')[1].split("\n}\n")[0]


def test_each_runtime_has_its_own_role():
    assert re.search(
        r'resource "aws_iam_role" "runtime" \{\s*for_each\s*= aws_ecr_repository.service', TF["runtime.tf"]
    )


def test_only_the_gateway_reaches_approvals_and_orders():
    """Review finding (P15): with one shared role, the orchestrator could mark its own approval approved."""
    statement = _statement("ApprovalsAndOrders")
    assert set(re.findall(r'"(dynamodb:\w+)"', statement)) == {
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:Scan",
        "dynamodb:ConditionCheckItem",
    }
    assert re.findall(r"aws_dynamodb_table\.(\w+)\.arn", statement) == ["approvals", "reorder_requests"]
    assert 'aws_iam_role.runtime["tools-gateway"]' in _attached("gateway_state")


def test_only_the_orchestrator_reaches_the_task_claims():
    statement = _statement("TaskClaims")
    assert set(re.findall(r'"(dynamodb:\w+)"', statement)) == {
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:ConditionCheckItem",
    }
    assert re.findall(r"aws_dynamodb_table\.(\w+)\.arn", statement) == ["task_claims"]
    assert 'aws_iam_role.runtime["orchestrator"]' in _attached("orchestrator_state")


def test_the_shared_runtime_policy_reaches_no_table():
    shared = TF["runtime.tf"].split('data "aws_iam_policy_document" "runtime"')[1].split("\n}\n")[0]
    assert "dynamodb" not in shared
    tables = set(re.findall(r"aws_dynamodb_table\.(\w+)\.arn", TF["runtime.tf"]))
    assert tables == set(STATE_TABLES)
    assert '"dynamodb:*"' not in ALL_TF
    assert "dynamodb:DeleteItem" not in ALL_TF  # a record is never deleted by the agents, only expired
