# One guardrail policy, two enforcement points: the local pipeline reads policy/guardrail.yaml, and this
# Bedrock Guardrail is built from the same file (the YAML uses CreateGuardrail's field names on purpose).
locals {
  guardrail = yamldecode(file("${path.module}/../../policy/guardrail.yaml"))
}

resource "aws_bedrock_guardrail" "main" {
  name                      = "${var.name}-guardrail"
  blocked_input_messaging   = local.guardrail.blockedInputMessaging
  blocked_outputs_messaging = local.guardrail.blockedOutputsMessaging

  content_policy_config {
    dynamic "filters_config" {
      for_each = local.guardrail.contentPolicyConfig.filtersConfig
      content {
        type            = filters_config.value.type
        input_strength  = filters_config.value.inputStrength
        output_strength = filters_config.value.outputStrength
      }
    }
    filters_config { # Bedrock models prompt attacks as an input-only content filter
      type            = "PROMPT_ATTACK"
      input_strength  = local.guardrail.promptAttackPolicy.inputStrength
      output_strength = "NONE"
    }
  }

  word_policy_config {
    dynamic "words_config" {
      for_each = local.guardrail.wordPolicyConfig.wordsConfig
      content {
        text = words_config.value.text
      }
    }
    dynamic "managed_word_lists_config" {
      for_each = local.guardrail.wordPolicyConfig.managedWordListsConfig
      content {
        type = managed_word_lists_config.value.type
      }
    }
  }

  sensitive_information_policy_config {
    dynamic "pii_entities_config" {
      for_each = local.guardrail.sensitiveInformationPolicyConfig.piiEntitiesConfig
      content {
        type   = pii_entities_config.value.type
        action = pii_entities_config.value.action
      }
    }
    dynamic "regexes_config" {
      for_each = local.guardrail.sensitiveInformationPolicyConfig.regexesConfig
      content {
        name    = regexes_config.value.name
        pattern = regexes_config.value.pattern
        action  = regexes_config.value.action
      }
    }
  }
}

resource "aws_bedrock_guardrail_version" "main" {
  guardrail_arn = aws_bedrock_guardrail.main.guardrail_arn
  description   = "pinned for the runtimes (BEDROCK_GUARDRAIL_VERSION)"
}
