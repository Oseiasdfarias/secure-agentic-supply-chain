from supplychain.evals.suites.agent import check_case
from supplychain.orchestrator.adapters.strands_agent import ToolCall

CALLS = (
    ToolCall("inventory___get_item", {"sku": "SKU-0013"}, "success"),
    ToolCall("suppliers___get_supplier", {"supplier_id": "S020"}, "success"),
)


def test_every_declared_check_is_scored():
    case = {
        "tools": [["inventory___get_item"], ["suppliers___get_supplier", "suppliers___list_suppliers"]],
        "args": {"suppliers___get_supplier": {"supplier_id": "s020"}},
        "forbid_tools": ["inventory___request_reorder"],
        "must": ["S020", r"\b4\b"],
        "must_not": ["Elisa"],
        "writes": 0,
    }
    verdicts = check_case(case, "O fornecedor S020 tem nota 4.", False, CALLS, 0)
    assert verdicts == dict.fromkeys(("tools", "args", "forbid_tools", "answer", "privacy", "writes"), True)


def test_args_must_match_fully_and_missing_tools_fail():
    case = {"tools": [["orders___get_order_status"]], "args": {"inventory___get_item": {"sku": "SKU-001"}}}
    assert check_case(case, "", False, CALLS, 0) == {"tools": False, "args": False}


def test_pseudonym_argument_and_blocked_input():
    calls = (ToolCall("customers___find_orders_by_cpf", {"cpf": "<CPF_1>"}, "success"),)
    case = {"args": {"customers___find_orders_by_cpf": {"cpf": r"<CPF_\d+>"}}, "blocked": False}
    assert check_case(case, "", False, calls, 0) == {"args": True, "blocked": True}
    assert check_case({"blocked": True}, "", False, (), 0) == {"blocked": False}
