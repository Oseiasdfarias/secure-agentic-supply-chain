# The minimum AWS side of the AgentCore deployment (P10, ADR 0025): network, identity, guardrail, images and
# the runtimes' role. AgentCore Runtime, Gateway and Memory are created by the steps in
# site/docs/aws/deploy.md from these outputs. Validated with `terraform validate`; never applied from here.
terraform {
  required_version = ">= 1.7"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.100, < 7.0"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "secure-agentic-supply-chain", ManagedBy = "terraform" }
  }
}
