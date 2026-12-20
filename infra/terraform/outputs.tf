output "private_subnet_ids" {
  value = aws_subnet.private[*].id
}

output "runtime_security_group_id" {
  value = aws_security_group.runtimes.id
}

output "runtime_role_arns" {
  value = { for k, r in aws_iam_role.runtime : k => r.arn }
}

output "discovery_url" {
  value = "https://cognito-idp.${var.region}.amazonaws.com/${aws_cognito_user_pool.main.id}/.well-known/openid-configuration"
}

output "client_ids" {
  value = { for k, c in aws_cognito_user_pool_client.persona : k => c.id }
}

output "guardrail" {
  value = { id = aws_bedrock_guardrail.main.guardrail_id, version = aws_bedrock_guardrail_version.main.version }
}

output "ecr_repositories" {
  value = { for k, r in aws_ecr_repository.service : k => r.repository_url }
}
