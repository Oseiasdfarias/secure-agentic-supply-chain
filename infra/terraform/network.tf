# ADR 0010 in AWS: private subnets with no route out. A runtime reaches AWS APIs only through the endpoints
# listed in policy/network-aws.yaml; nothing here creates an internet gateway, a NAT gateway or a public IP.
locals {
  network = yamldecode(file("${path.module}/../../policy/network-aws.yaml"))
}

data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true # private DNS names of the interface endpoints
  tags                 = { Name = "${var.name}-vpc" }
}

resource "aws_subnet" "private" {
  count                   = 2
  vpc_id                  = aws_vpc.main.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 4, count.index)
  availability_zone       = data.aws_availability_zones.available.names[count.index]
  map_public_ip_on_launch = false
  tags                    = { Name = "${var.name}-private-${count.index}" }
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "${var.name}-private" } # local route only: no default route
}

resource "aws_route_table_association" "private" {
  count          = 2
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

resource "aws_security_group" "runtimes" {
  name        = "${var.name}-runtimes"
  description = "AgentCore runtimes: out to the VPC endpoints only"
  vpc_id      = aws_vpc.main.id
}

resource "aws_security_group" "endpoints" {
  name        = "${var.name}-endpoints"
  description = "Interface endpoints: in from the runtimes only"
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "endpoints_from_runtimes" {
  security_group_id            = aws_security_group.endpoints.id
  referenced_security_group_id = aws_security_group.runtimes.id
  ip_protocol                  = "tcp"
  from_port                    = local.network.endpointIngress.port
  to_port                      = local.network.endpointIngress.port
}

resource "aws_vpc_security_group_egress_rule" "runtimes_to_endpoints" {
  security_group_id            = aws_security_group.runtimes.id
  referenced_security_group_id = aws_security_group.endpoints.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}

resource "aws_vpc_security_group_egress_rule" "runtimes_to_s3" {
  security_group_id = aws_security_group.runtimes.id
  prefix_list_id    = aws_vpc_endpoint.gateway["s3"].prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "runtimes_to_dynamodb" {
  security_group_id = aws_security_group.runtimes.id
  prefix_list_id    = aws_vpc_endpoint.gateway["dynamodb"].prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_endpoint" "interface" {
  for_each            = toset(local.network.interfaceEndpoints)
  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.region}.${each.value}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = aws_subnet.private[*].id
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = { Name = "${var.name}-${each.value}" }
}

resource "aws_vpc_endpoint" "gateway" {
  for_each          = toset(local.network.gatewayEndpoints)
  vpc_id            = aws_vpc.main.id
  service_name      = "com.amazonaws.${var.region}.${each.value}"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private.id]
}
