"""确定性离线 Agent 替身：走与在线一致的工具调用与 trace 记录逻辑。"""

from __future__ import annotations

import os
import re
import time
from datetime import date
from typing import Any, Callable

from app.domain import (
    DATASET_VERSION,
    REFERENCE_DATE,
    calculate_days_since_signed,
    lookup_order,
    search_policy,
)

PROMPT_VERSION = "v1"
OFFLINE_MODEL_ID = "offline-stub"
# 使用字母/数字边界而非 \b，避免中文紧贴订单号（如“A100能退吗”）时漏匹配
ORDER_ID_PATTERN = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]\d{3})(?![A-Za-z0-9])")


def _execute_tool(
    trace: list[dict[str, Any]],
    turn: int,
    tool_name: str,
    args: dict[str, Any],
    func: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    """统一工具执行包装器：记录轮次、参数、返回摘要、状态与耗时。"""
    start = time.perf_counter()
    try:
        result = func(**args)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        trace.append(
            {
                "turn": turn,
                "tool_name": tool_name,
                "args": args,
                "summary": _summarize_tool_result(tool_name, result),
                "status": "ok",
                "latency_ms": latency_ms,
            }
        )
        return result
    except Exception as exc:  # pragma: no cover - 防御性兜底
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        trace.append(
            {
                "turn": turn,
                "tool_name": tool_name,
                "args": args,
                "summary": f"tool_error: {exc}",
                "status": "tool_error",
                "latency_ms": latency_ms,
            }
        )
        raise


def _summarize_tool_result(tool_name: str, result: dict[str, Any]) -> str:
    if tool_name == "lookup_order":
        if not result.get("found"):
            return f"order_id={result.get('order_id')} -> not_found"
        return (
            f"order_id={result.get('order_id')}, "
            f"status={result.get('status')}, signed_on={result.get('signed_on')}"
        )
    if tool_name == "search_policy":
        return (
            f"policy_id={result.get('policy_id')}, "
            f"window_days={result.get('window_days')}"
        )
    return str(result)


def _extract_last_order_id(history: list[dict[str, Any]]) -> str | None:
    """从当前会话的历史 trace 中提取最近一次查询过的订单号。"""
    for run in reversed(history):
        for step in reversed(run.get("trace", [])):
            if step.get("tool_name") == "lookup_order":
                order_id = step.get("args", {}).get("order_id")
                if order_id:
                    return str(order_id).upper()
    return None


def run_offline_agent(
    session_id: str,
    message: str,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """执行一轮离线售后查询，支持同会话多轮追问、切单与故障注入演练。"""
    _ = session_id  # 会话隔离由调用方按 session_id 查询 history 保证
    trace: list[dict[str, Any]] = []
    history_runs = history or []

    mentioned_orders = [m.upper() for m in ORDER_ID_PATTERN.findall(message)]
    last_order_id = _extract_last_order_id(history_runs)
    inject_stale_bug = os.getenv("INJECT_STALE_ORDER_BUG", "0") == "1"

    if inject_stale_bug and last_order_id and mentioned_orders:
        # ⚠️ 故障演练（明确标注为植入缺陷）：故意忽略本轮新订单号，沿用上一轮旧订单号
        order_id = last_order_id
    elif mentioned_orders:
        # 正常逻辑：本轮明确提及订单号时，以最后一个订单号为准（支持“改查 B200 呢？”）
        order_id = mentioned_orders[-1]
    elif last_order_id:
        # 正常逻辑：本轮未提及订单号但同一会话查过订单，承接上一轮（如“那是第几天？”）
        order_id = last_order_id
    else:
        return {
            "answer": "请提供您要查询的订单号（例如 A100 或 B200），我为您核实是否可退货。",
            "outcome": "need_order_id",
            "trace": trace,
            "mode": "offline",
            "dataset_version": DATASET_VERSION,
            "model_id": OFFLINE_MODEL_ID,
            "prompt_version": PROMPT_VERSION,
        }

    try:
        order_info = _execute_tool(
            trace=trace,
            turn=1,
            tool_name="lookup_order",
            args={"order_id": order_id},
            func=lookup_order,
        )
    except TimeoutError:
        return {
            "answer": "暂时无法核实：订单查询服务超时，请稍后重试。",
            "outcome": "unknown",
            "trace": trace,
            "mode": "offline",
            "dataset_version": DATASET_VERSION,
            "model_id": OFFLINE_MODEL_ID,
            "prompt_version": PROMPT_VERSION,
        }

    if not order_info["found"]:
        return {
            "answer": f"订单 {order_id}：订单不存在，无法判断退货资格。",
            "outcome": "not_found",
            "trace": trace,
            "mode": "offline",
            "dataset_version": DATASET_VERSION,
            "model_id": OFFLINE_MODEL_ID,
            "prompt_version": PROMPT_VERSION,
        }

    if order_info["status"] != "delivered" or not order_info["signed_on"]:
        return {
            "answer": f"订单 {order_id} 尚未签收，暂不涉及签收后退货时效。",
            "outcome": "not_delivered",
            "trace": trace,
            "mode": "offline",
            "dataset_version": DATASET_VERSION,
            "model_id": OFFLINE_MODEL_ID,
            "prompt_version": PROMPT_VERSION,
        }

    signed_on_str = str(order_info["signed_on"])
    try:
        policy_info = _execute_tool(
            trace=trace,
            turn=2,
            tool_name="search_policy",
            args={"signed_on": signed_on_str},
            func=search_policy,
        )
    except TimeoutError:
        return {
            "answer": "暂时无法核实：售后规则查询服务超时，请稍后重试。",
            "outcome": "unknown",
            "trace": trace,
            "mode": "offline",
            "dataset_version": DATASET_VERSION,
            "model_id": OFFLINE_MODEL_ID,
            "prompt_version": PROMPT_VERSION,
        }

    days = calculate_days_since_signed(date.fromisoformat(signed_on_str), REFERENCE_DATE)
    window_days = int(policy_info["window_days"])
    policy_id = str(policy_info["policy_id"])
    policy_text = str(policy_info["text"])

    if days <= window_days:
        outcome = "eligible"
        answer = (
            f"订单 {order_id} 可退货。签收日期为 {signed_on_str}，"
            f"截至 {REFERENCE_DATE.isoformat()} 已签收第 {days} 天，"
            f"适用{policy_id}（{window_days}天内可退）。依据：{policy_text}"
        )
    else:
        outcome = "ineligible"
        answer = (
            f"订单 {order_id} 不可退货。签收日期为 {signed_on_str}，"
            f"截至 {REFERENCE_DATE.isoformat()} 已签收第 {days} 天，"
            f"超出{policy_id}规定的 {window_days} 天退货期。依据：{policy_text}"
        )

    return {
        "answer": answer,
        "outcome": outcome,
        "trace": trace,
        "mode": "offline",
        "dataset_version": DATASET_VERSION,
        "model_id": OFFLINE_MODEL_ID,
        "prompt_version": PROMPT_VERSION,
    }
