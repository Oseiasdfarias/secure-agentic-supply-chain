# State the agents keep between runs (P15, P16; ADR 0027, 0028): the approval records, the orders an
# approval caused (one transaction writes both), and who runs each session right now (task claims).
# On demand, encrypted, with point-in-time recovery. Only an approval expires: pending, with its action;
# decided, after a year. Orders stay. A claim stays too: its fencing token must outlive every lease.
resource "aws_dynamodb_table" "approvals" {
  name         = "${var.name}-approvals"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "approval_id"

  attribute {
    name = "approval_id"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  server_side_encryption {
    enabled = true
  }

  point_in_time_recovery {
    enabled = true
  }
}

resource "aws_dynamodb_table" "reorder_requests" {
  name         = "${var.name}-reorder-requests"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "approval_id" # the approval is the order's idempotency key

  attribute {
    name = "approval_id"
    type = "S"
  }

  server_side_encryption {
    enabled = true
  }

  point_in_time_recovery {
    enabled = true
  }
}

resource "aws_dynamodb_table" "task_claims" {
  name         = "${var.name}-task-claims"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "resource"

  attribute {
    name = "resource"
    type = "S"
  }

  server_side_encryption {
    enabled = true
  }

  point_in_time_recovery {
    enabled = true
  }
}
