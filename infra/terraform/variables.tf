variable "region" {
  type        = string
  description = "AWS region with Bedrock and AgentCore."
  default     = "us-east-1"
}

variable "name" {
  type        = string
  description = "Prefix for every resource name."
  default     = "supplychain"
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16"
}

variable "model_arns" {
  type        = list(string)
  description = "Foundation-model and inference-profile ARNs the runtimes may invoke (InvokeModel)."
  default     = []
}
