"""One request, step by step, with the security layers it crosses."""

from __future__ import annotations

from pathlib import Path

from diagrams.onprem.client import User
from diagrams.programming.framework import FastAPI

from diagrams_src._common import CONTROL_FILL, DANGER, WARN, brand, diagram, edge, light, step, zone

NAME = "request-flow"


def render(out_dir: Path, fmt: str = "png") -> Path:
    with diagram("Request flow — security layers", out_dir, NAME, fmt=fmt):
        user = light(User, "user")
        bff = FastAPI("bff")

        with zone("orchestrator (semi-trusted)", "semi"):
            with zone("security layers", "sg"):
                jwt = step("1 JWT verify\nissuer · client · scope", CONTROL_FILL)
                inp = step("2 input guardrail\nwords · injection · content", CONTROL_FILL)
                pii = step("3 PII → pseudonyms\nCPF → <CPF_1>", CONTROL_FILL)
                out = step("8 output guardrail\nresidual PII · regex · words", CONTROL_FILL)
            memory_read = step("4 memory read\n(pseudonymized)")
            dispatch = step("6 orchestrator dispatch\ntool / A2A allowlist")
            memory_write = step("9 memory write\n(pseudonymized)")
            answer = step("10 answer + security trace\n→ bff (SSE)")

        with zone("untrusted: LLM", "untrusted"):
            llm = brand("openai", "5 LLM")

        with zone("trusted: real PII", "trusted"):
            tools = brand("mcp", "6a tools-gateway\n(scope per tool)")
            vault = brand("valkey", "vault")

        with zone("untrusted content", "untrusted"):
            kb = brand("agentcore", "7 kb-specialist (A2A)")
            search = brand("opensearch", "OpenSearch")

        user >> bff >> jwt >> inp >> pii >> memory_read
        memory_read >> edge("pseudonymized text only", DANGER) >> llm
        llm >> edge("tool / A2A request") >> dispatch
        dispatch >> edge("MCP + JWT") >> tools
        tools >> edge("resolve") >> vault
        dispatch >> edge("A2A") >> kb
        kb << edge("untrusted content", WARN, dashed=True) << search
        tools >> edge("re-pseudonymized result", constraint="false") >> pii
        kb >> edge("re-pseudonymized result", WARN, constraint="false") >> pii
        llm >> edge("final answer") >> out >> memory_write >> answer
    return out_dir / f"{NAME}.{fmt}"
