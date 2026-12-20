# Images and the roles the AgentCore runtimes assume. Least privilege: the models listed in model_arns,
# ApplyGuardrail on this guardrail only, its own logs. Memory, Gateway and the vault secrets are scoped when
# those resources exist (deploy guide, step 6).
resource "aws_ecr_repository" "service" {
  for_each             = toset(["orchestrator", "kb-specialist", "tools-gateway"])
  name                 = "${var.name}/${each.value}"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
}

data "aws_iam_policy_document" "assume_agentcore" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock-agentcore.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

# One role per runtime (P15, P16 review): the models, the guardrail, the images and the logs are the same for
# all three; the state tables are not. Only the tools-gateway writes approvals and orders, so neither the
# orchestrator nor an agent runtime can approve its own reorder on AWS (as ACL ~approval:* does on Valkey).
resource "aws_iam_role" "runtime" {
  for_each           = aws_ecr_repository.service
  name               = "${var.name}-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.assume_agentcore.json
}

data "aws_iam_policy_document" "runtime" {
  dynamic "statement" {
    for_each = length(var.model_arns) > 0 ? [1] : []
    content {
      sid       = "InvokeTheChosenModels"
      actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      resources = var.model_arns
    }
  }
  statement {
    sid       = "ApplyThisGuardrail"
    actions   = ["bedrock:ApplyGuardrail"]
    resources = [aws_bedrock_guardrail.main.guardrail_arn]
  }
  statement {
    sid       = "PullOwnImages"
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
    resources = [for r in aws_ecr_repository.service : r.arn]
  }
  statement {
    sid       = "EcrToken"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"] # this action has no resource-level permissions
  }
  statement {
    sid       = "OwnLogs"
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/bedrock-agentcore/*"]
  }
}

resource "aws_iam_role_policy" "runtime" {
  for_each = aws_iam_role.runtime
  name     = "${var.name}-${each.key}"
  role     = each.value.id
  policy   = data.aws_iam_policy_document.runtime.json
}

# P15: the approval records and the orders, written together in one transaction; no delete.
data "aws_iam_policy_document" "gateway_state" {
  statement {
    sid = "ApprovalsAndOrders"
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
      "dynamodb:Scan",
      "dynamodb:ConditionCheckItem",
    ]
    resources = [aws_dynamodb_table.approvals.arn, aws_dynamodb_table.reorder_requests.arn]
  }
}

resource "aws_iam_role_policy" "gateway_state" {
  name   = "${var.name}-tools-gateway-state"
  role   = aws_iam_role.runtime["tools-gateway"].id
  policy = data.aws_iam_policy_document.gateway_state.json
}

# P16: the task claims; the fenced write checks a claim in the same transaction. No scan, no delete.
data "aws_iam_policy_document" "orchestrator_state" {
  statement {
    sid = "TaskClaims"
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
      "dynamodb:ConditionCheckItem",
    ]
    resources = [aws_dynamodb_table.task_claims.arn]
  }
}

resource "aws_iam_role_policy" "orchestrator_state" {
  name   = "${var.name}-orchestrator-state"
  role   = aws_iam_role.runtime["orchestrator"].id
  policy = data.aws_iam_policy_document.orchestrator_state.json
}
