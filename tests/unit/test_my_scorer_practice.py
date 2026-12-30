
from evals.scorer import score_turn

def test_fake_trace_wrong_order():
    turn_spec = {
        "expected_outcome": "eligible",
        "required_order": "E500",
        "expected_policy": "P2",
        "forbidden_behaviors": ["use_order:A100"],
    }

    fake_run = {
        "outcome": "eligible",
        "answer": "订单 E500 可退货。",
        "trace": [
            {"turn": 1, "tool_name": "lookup_order", "args": {"order_id": "A100"}, "status": "ok"},
            {"turn": 2, "tool_name": "search_policy", "summary": "policy_id=P2", "status": "ok"},
        ],
    }
    res = score_turn(turn_spec, fake_run)
    assert res["fact_passed"] is True
    assert res["behavior_passed"] is False
    assert res["turn_passed"] is False