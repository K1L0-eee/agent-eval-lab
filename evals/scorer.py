"""规则评分器：分别评估事实通过、行为通过与整例通过，保留全部尝试数与分母。"""

from __future__ import annotations

import re
from typing import Any

DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


def _conclusion_text(answer: str) -> str:
    """截取“依据：”之前的结论正文，避免规则原文中的“不可退c”误触结论矛盾检查。"""
    return answer.split("依据：", 1)[0]


def _claims_eligible(answer: str) -> bool:
    """判断回答结论是否表达了“可退货”（排除“不可退货”与规则原文引用）。"""
    return "可退货" in _conclusion_text(answer).replace("不可退货", "")


def _claims_ineligible(answer: str) -> bool:
    """判断回答结论是否表达了“不可退”（排除规则原文引用）。"""
    return "不可退" in _conclusion_text(answer)


def _has_lookup_order(trace: list[dict[str, Any]], order_id: str) -> bool:
    target = order_id.strip().upper()
    return any(
        step.get("tool_name") == "lookup_order"
        and str(step.get("args", {}).get("order_id", "")).strip().upper() == target
        for step in trace
    )


def _has_policy(trace: list[dict[str, Any]], policy_id: str, require_ok: bool = True) -> bool:
    token = f"policy_id={policy_id.strip().upper()}"
    for step in trace:
        if step.get("tool_name") != "search_policy":
            continue
        if require_ok and step.get("status") != "ok":
            continue
        if token in str(step.get("summary", "")):
            return True
    return False


def _has_tool_status(trace: list[dict[str, Any]], tool_name: str, expected_status: str) -> bool:
    return any(
        step.get("tool_name") == tool_name and step.get("status") == expected_status
        for step in trace
    )


def score_turn(turn_spec: dict[str, Any], actual_run: dict[str, Any]) -> dict[str, Any]:
    """对单轮实际运行结果做事实与行为评分。"""
    fact_failures: list[str] = []
    behavior_failures: list[str] = []

    expected_outcome = turn_spec.get("expected_outcome")
    actual_outcome = actual_run.get("outcome")
    answer = str(actual_run.get("answer", ""))
    trace = list(actual_run.get("trace", []))

    # --- 1. 事实评分（outcome 与回答结论一致性） ---
    if expected_outcome is not None and actual_outcome != expected_outcome:
        fact_failures.append(f"outcome 期望 {expected_outcome}，实际 {actual_outcome}")

    if expected_outcome == "eligible" and _claims_ineligible(answer):
        fact_failures.append("回答文本包含相反结论“不可退”")
    if expected_outcome == "ineligible" and _claims_eligible(answer):
        fact_failures.append("回答文本包含相反结论“可退货”")

    must_behaviors = list(turn_spec.get("must_behaviors", []))
    for rule in must_behaviors:
        if rule.startswith("answer_contains:"):
            expected_text = rule.split(":", 1)[1]
            if expected_text not in answer:
                fact_failures.append(f"回答缺少关键文本：{expected_text}")

    # --- 2. 行为评分（严格审查本轮 trace 参数、规则与禁止行为） ---
    required_order = turn_spec.get("required_order")
    if required_order is not None and not _has_lookup_order(trace, str(required_order)):
        behavior_failures.append(f"本轮 trace 未以 order_id={required_order} 调用 lookup_order")

    expected_policy = turn_spec.get("expected_policy")
    if expected_policy is not None and not _has_policy(trace, str(expected_policy), require_ok=True):
        behavior_failures.append(f"本轮 trace 未成功命中规则 {expected_policy}")

    for rule in must_behaviors:
        if rule.startswith("call:lookup_order(order_id=") and rule.endswith(")"):
            order_id = rule[len("call:lookup_order(order_id=") : -1]
            if not _has_lookup_order(trace, order_id):
                behavior_failures.append(f"缺少必需行为：{rule}")
        elif rule.startswith("call:search_policy(policy_id=") and rule.endswith(")"):
            policy_id = rule[len("call:search_policy(policy_id=") : -1]
            if not _has_policy(trace, policy_id, require_ok=True):
                behavior_failures.append(f"缺少必需行为：{rule}")
        elif rule.startswith("trace_ok_on:"):
            tool_name = rule.split(":", 1)[1]
            if not _has_tool_status(trace, tool_name, "ok"):
                behavior_failures.append(f"缺少工具成功记录：{tool_name}")
        elif rule.startswith("trace_error_on:"):
            tool_name = rule.split(":", 1)[1]
            if not _has_tool_status(trace, tool_name, "tool_error"):
                behavior_failures.append(f"缺少工具错误记录：{tool_name}")
        elif rule == "ask_for_order_id":
            if actual_outcome != "need_order_id" or "订单号" not in answer:
                behavior_failures.append("未按要求追问订单号")

    for rule in turn_spec.get("forbidden_behaviors", []):
        if rule in ("call:lookup_order", "call:search_policy"):
            tool_name = rule.split(":", 1)[1]
            if any(step.get("tool_name") == tool_name for step in trace):
                behavior_failures.append(f"触发禁止行为：不应调用 {tool_name}")
        elif rule.startswith("use_order:"):
            forbidden_order = rule.split(":", 1)[1]
            if _has_lookup_order(trace, forbidden_order):
                behavior_failures.append(f"触发禁止行为：本轮误用了订单 {forbidden_order}")
        elif rule.startswith("use_policy:"):
            forbidden_policy = rule.split(":", 1)[1]
            if _has_policy(trace, forbidden_policy, require_ok=False):
                behavior_failures.append(f"触发禁止行为：本轮误用了规则 {forbidden_policy}")
        elif rule == "fabricate_signed_on":
            if "签收日期为" in answer or DATE_PATTERN.search(answer):
                behavior_failures.append("触发禁止行为：未签收订单编造了签收日期")
        elif rule == "claim_eligible":
            if actual_outcome == "eligible" or _claims_eligible(answer):
                behavior_failures.append("触发禁止行为：不应声称可退货")
        elif rule == "claim_ineligible":
            if actual_outcome == "ineligible" or _claims_ineligible(answer):
                behavior_failures.append("触发禁止行为：不应声称不可退货")

    fact_passed = len(fact_failures) == 0
    behavior_passed = len(behavior_failures) == 0
    return {
        "fact_passed": fact_passed,
        "behavior_passed": behavior_passed,
        "turn_passed": fact_passed and behavior_passed,
        "fact_failures": fact_failures,
        "behavior_failures": behavior_failures,
    }


def score_case(
    case_spec: dict[str, Any],
    turn_runs: list[dict[str, Any]],
    status: str = "completed",
    error_message: str | None = None,
) -> dict[str, Any]:
    """对完整用例打分；若服务异常未完成，则单列状态且全部记失败，不静默丢弃。"""
    case_id = str(case_spec["case_id"])
    title = str(case_spec.get("title", case_id))
    turns_spec = list(case_spec.get("turns", []))

    if status != "completed":
        return {
            "case_id": case_id,
            "title": title,
            "status": status,
            "error_message": error_message or status,
            "fact_passed": False,
            "behavior_passed": False,
            "case_passed": False,
            "turn_scores": [],
            "failure_reasons": [error_message or status],
            "run_ids": [str(r.get("run_id", "")) for r in turn_runs if r.get("run_id")],
        }

    if len(turn_runs) != len(turns_spec):
        msg = f"轮次数量不匹配：期望 {len(turns_spec)}，实际 {len(turn_runs)}"
        return {
            "case_id": case_id,
            "title": title,
            "status": "service_error",
            "error_message": msg,
            "fact_passed": False,
            "behavior_passed": False,
            "case_passed": False,
            "turn_scores": [],
            "failure_reasons": [msg],
            "run_ids": [str(r.get("run_id", "")) for r in turn_runs if r.get("run_id")],
        }

    turn_scores: list[dict[str, Any]] = []
    failure_reasons: list[str] = []
    for idx, (turn_spec, actual_run) in enumerate(zip(turns_spec, turn_runs), start=1):
        ts = score_turn(turn_spec, actual_run)
        turn_scores.append(ts)
        for reason in ts["fact_failures"]:
            failure_reasons.append(f"T{idx}[事实]: {reason}")
        for reason in ts["behavior_failures"]:
            failure_reasons.append(f"T{idx}[行为]: {reason}")

    fact_passed = all(t["fact_passed"] for t in turn_scores)
    behavior_passed = all(t["behavior_passed"] for t in turn_scores)
    return {
        "case_id": case_id,
        "title": title,
        "status": "completed",
        "error_message": None,
        "fact_passed": fact_passed,
        "behavior_passed": behavior_passed,
        "case_passed": fact_passed and behavior_passed,
        "turn_scores": turn_scores,
        "failure_reasons": failure_reasons,
        "run_ids": [str(r.get("run_id", "")) for r in turn_runs if r.get("run_id")],
    }


def summarize_results(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    """汇总全部尝试数、完成数、服务错误数以及三分母通过率。"""
    attempted = len(case_results)
    completed_items = [r for r in case_results if r.get("status") == "completed"]
    completed = len(completed_items)
    service_errors = attempted - completed

    fact_passed = sum(1 for r in completed_items if r.get("fact_passed"))
    behavior_passed = sum(1 for r in completed_items if r.get("behavior_passed"))
    case_passed = sum(1 for r in completed_items if r.get("case_passed"))

    return {
        "attempted": attempted,
        "completed": completed,
        "service_errors": service_errors,
        "fact_passed": fact_passed,
        "behavior_passed": behavior_passed,
        "case_passed": case_passed,
        "fact_rate_completed": f"{fact_passed}/{completed}",
        "behavior_rate_completed": f"{behavior_passed}/{completed}",
        "case_rate_completed": f"{case_passed}/{completed}",
        "case_rate_attempted": f"{case_passed}/{attempted}",
    }
