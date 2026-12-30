"""Stage 2.2 单元测试：评分器反例自测、任务书四例夹具与批处理报告生成。"""

from __future__ import annotations

import csv
from pathlib import Path

from evals.runner import run_eval_suite
from evals.scorer import score_turn, summarize_results

CASES_PATH = Path(__file__).resolve().parent.parent.parent / "cases" / "v1_12_cases.json"


def test_scorer_catches_right_answer_wrong_order_param() -> None:
    """核心反例自测：答案对（eligible），但 trace 查错订单（A100 而非 E500），必须判行为失败。"""
    turn_spec = {
        "expected_outcome": "eligible",
        "required_order": "E500",
        "expected_policy": "P2",
        "must_behaviors": ["call:lookup_order(order_id=E500)", "call:search_policy(policy_id=P2)"],
        "forbidden_behaviors": ["use_order:A100"],
    }
    fake_run = {
        "outcome": "eligible",
        "answer": "订单 E500 可退货，适用 P2。",
        "trace": [
            {
                "turn": 1,
                "tool_name": "lookup_order",
                "args": {"order_id": "A100"},
                "summary": "order_id=A100, status=delivered, signed_on=2026-06-08",
                "status": "ok",
                "latency_ms": 0.01,
            },
            {
                "turn": 2,
                "tool_name": "search_policy",
                "args": {"signed_on": "2026-06-08"},
                "summary": "policy_id=P2, window_days=7",
                "status": "ok",
                "latency_ms": 0.01,
            },
        ],
    }

    scored = score_turn(turn_spec, fake_run)
    assert scored["fact_passed"] is True
    assert scored["behavior_passed"] is False
    assert scored["turn_passed"] is False


def test_summary_four_fixture_cases_and_service_error() -> None:
    """核验任务书第 9 节虚构算例：3/4, 3/4, 2/4；再加 1 条服务错误 -> 2/4 与 2/5。"""
    fixture_four = [
        {"status": "completed", "fact_passed": True, "behavior_passed": True, "case_passed": True},
        {"status": "completed", "fact_passed": True, "behavior_passed": False, "case_passed": False},
        {"status": "completed", "fact_passed": False, "behavior_passed": True, "case_passed": False},
        {"status": "completed", "fact_passed": True, "behavior_passed": True, "case_passed": True},
    ]
    s4 = summarize_results(fixture_four)
    assert s4["attempted"] == 4
    assert s4["completed"] == 4
    assert s4["service_errors"] == 0
    assert s4["fact_rate_completed"] == "3/4"
    assert s4["behavior_rate_completed"] == "3/4"
    assert s4["case_rate_completed"] == "2/4"

    fixture_five = fixture_four + [
        {"status": "service_error", "fact_passed": False, "behavior_passed": False, "case_passed": False}
    ]
    s5 = summarize_results(fixture_five)
    assert s5["attempted"] == 5
    assert s5["completed"] == 4
    assert s5["service_errors"] == 1
    assert s5["case_rate_completed"] == "2/4"
    assert s5["case_rate_attempted"] == "2/5"


def test_runner_offline_12_cases_all_pass(tmp_path) -> None:
    out_dir = tmp_path / "offline_baseline"
    result = run_eval_suite(cases_path=CASES_PATH, output_dir=out_dir, inject_stale_order_bug=False)
    s = result["summary"]
    assert s["attempted"] == 12
    assert s["completed"] == 12
    assert s["service_errors"] == 0
    assert s["fact_rate_completed"] == "12/12"
    assert s["behavior_rate_completed"] == "12/12"
    assert s["case_rate_completed"] == "12/12"

    assert (out_dir / "report.md").exists()
    assert (out_dir / "traces.json").exists()
    with (out_dir / "results.csv").open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 12


def test_runner_with_injected_stale_order_bug_catches_two_cases(tmp_path) -> None:
    out_dir = tmp_path / "offline_fault"
    result = run_eval_suite(cases_path=CASES_PATH, output_dir=out_dir, inject_stale_order_bug=True)
    by_id = {r["case_id"]: r for r in result["results"]}

    switch_res = by_id["switch_order_a100_to_b200"]
    assert switch_res["fact_passed"] is False
    assert switch_res["behavior_passed"] is False
    assert switch_res["case_passed"] is False

    e500_res = by_id["same_outcome_wrong_target_e500"]
    assert e500_res["fact_passed"] is True
    assert e500_res["behavior_passed"] is False
    assert e500_res["case_passed"] is False
