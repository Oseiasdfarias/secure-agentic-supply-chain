from types import SimpleNamespace

from supplychain.orchestrator.adapters.progress_hooks import ProgressHooks
from supplychain.orchestrator.application.progress import streaming


def test_a_tool_call_is_reported_by_name_only() -> None:
    seen: list[tuple[str, dict]] = []
    event = SimpleNamespace(tool_use={"name": "get_stock", "input": {"sku": "<CPF_1>"}, "toolUseId": "t1"})
    with streaming(lambda kind, data: seen.append((kind, data))):
        ProgressHooks()._before_tool(event)  # type: ignore[arg-type]
    assert seen == [("tool_call", {"name": "get_stock"})]
