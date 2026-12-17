# Cognito in the place of Keycloak (ADR 0005): a resource server with the same scopes and the two personas
# as client-credentials clients. Every AgentCore authorizer uses the pool's discovery URL.
resource "aws_cognito_user_pool" "main" {
  name = "${var.name}-pool"
}

resource "aws_cognito_user_pool_domain" "main" {
  domain       = "${var.name}-${data.aws_caller_identity.current.account_id}"
  user_pool_id = aws_cognito_user_pool.main.id
}

resource "aws_cognito_resource_server" "api" {
  identifier   = "supplychain"
  name         = "supplychain"
  user_pool_id = aws_cognito_user_pool.main.id
  scope {
    scope_name        = "read"
    scope_description = "Read stock, orders, suppliers"
  }
  scope {
    scope_name        = "write"
    scope_description = "Ask for writes (each one approved by a person, ADR 0018)"
  }
  scope {
    scope_name        = "approve"
    scope_description = "Approve or reject a pending write"
  }
}

locals {
  personas = {
    analyst    = ["supplychain/read"]
    supervisor = ["supplychain/read", "supplychain/write"]
  }
}

resource "aws_cognito_user_pool_client" "persona" {
  for_each                             = local.personas
  name                                 = "${each.key}-client"
  user_pool_id                         = aws_cognito_user_pool.main.id
  generate_secret                      = true
  allowed_oauth_flows                  = ["client_credentials"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_scopes                 = each.value
  access_token_validity                = 15
  token_validity_units {
    access_token = "minutes"
  }
  depends_on = [aws_cognito_resource_server.api]
}

data "aws_caller_identity" "current" {}
