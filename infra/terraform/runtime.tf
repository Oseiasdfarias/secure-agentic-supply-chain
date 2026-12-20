# Images and the role the AgentCore runtimes assume. Least privilege: the models listed in model_arns,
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

resource "aws_iam_role" "runtime" {
  name               = "${var.name}-runtime"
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
    sid = "OwnStateTables" # P15, P16: a transaction needs each write's own action; no delete
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
      "dynamodb:Scan",
      "dynamodb:ConditionCheckItem",
    ]
    resources = [
      aws_dynamodb_table.approvals.arn,
      aws_dynamodb_table.reorder_requests.arn,
      aws_dynamodb_table.task_claims.arn,
    ]
  }
  statement {
    sid       = "OwnLogs"
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/bedrock-agentcore/*"]
  }
}

resource "aws_iam_role_policy" "runtime" {
  name   = "${var.name}-runtime"
  role   = aws_iam_role.runtime.id
  policy = data.aws_iam_policy_document.runtime.json
}
