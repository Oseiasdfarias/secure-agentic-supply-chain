"""LiteLLM proxy callbacks (P11): the classification barrier before each call, and one usage line per call
(model, persona, tokens, cost) in a JSONL file that scripts/cost_report.py turns into a report.

Loaded by the proxy as ``callbacks.handler`` (config.yaml); runs in the proxy's own environment."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger

sys.path.insert(0, str(Path(__file__).parent))
from barrier import load, refusal

POLICY = Path(os.environ.get("POLICY_PATH", "policy/data-classification.yaml"))
USAGE_LOG = Path(os.environ.get("LITELLM_USAGE_LOG", ".data/litellm-usage.jsonl"))


class Handler(CustomLogger):
    def __init__(self) -> None:
        super().__init__()
        self.confidential, self.prefix = load(POLICY)

    async def async_pre_call_hook(
        self, user_api_key_dict: Any, cache: Any, data: dict, call_type: Any
    ) -> Any:
        reason = refusal(
            str(data.get("model", "")), data.get("messages") or [], self.confidential, self.prefix
        )
        if reason:
            raise HTTPException(status_code=403, detail=reason)
        return data

    async def async_log_success_event(
        self, kwargs: Any, response_obj: Any, start_time: Any, end_time: Any
    ) -> None:
        log = kwargs.get("standard_logging_object") or {}
        line = {
            "ts": time.time(),
            "alias": log.get("model_group") or "",  # the alias that answered (after a fallback: local-large)
            "provider_model": log.get("model") or kwargs.get("model"),  # e.g. ollama_chat/qwen2.5:3b
            "user": log.get("end_user") or kwargs.get("user") or "",
            "prompt_tokens": log.get("prompt_tokens", 0),
            "completion_tokens": log.get("completion_tokens", 0),
            "cost": kwargs.get("response_cost") or log.get("response_cost") or 0.0,
            "seconds": (end_time - start_time).total_seconds(),
        }
        USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with USAGE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")


handler = Handler()
