"""领域数据、日期计算与只读工具（Day 1：A100 / B200）。"""

from __future__ import annotations

from datetime import date

# 固定参考日期：2026-06-15（上海本地自然日）
REFERENCE_DATE = date(2026, 6, 15)
DATASET_VERSION = "v1-day1-ab"

ORDERS: dict[str, dict[str, str | None]] = {
    "A100": {
        "order_id": "A100",
        "status": "delivered",
        "signed_on": "2026-06-08",
    },
    "B200": {
        "order_id": "B200",
        "status": "delivered",
        "signed_on": "2026-06-07",
    },
}

POLICIES: dict[str, dict[str, int | str]] = {
    "P2": {
        "policy_id": "P2",
        "effective_from": "2026-06-01",
        "window_days": 7,
        "text": "规则 P2：自 2026-06-01 起签收的订单，签收后 7 天内可退（含第 7 天，第 8 天起不可退）。",
    },
    "P1": {
        "policy_id": "P1",
        "effective_from": "1970-01-01",
        "window_days": 15,
        "text": "规则 P1：2026-06-01 前签收的订单，签收后 15 天内可退（含第 15 天）。",
    },
}


def calculate_days_since_signed(
    signed_on: date,
    reference_date: date = REFERENCE_DATE,
) -> int:
    """计算签收日到参考日的自然日天数差（独立可测函数）。"""
    return (reference_date - signed_on).days


def lookup_order(order_id: str) -> dict[str, object]:
    """只读工具：按订单号查询订单状态与签收日。"""
    normalized = order_id.strip().upper()
    order = ORDERS.get(normalized)
    if order is None:
        return {
            "found": False,
            "order_id": normalized,
            "status": "not_found",
            "signed_on": None,
        }
    return {
        "found": True,
        "order_id": order["order_id"],
        "status": order["status"],
        "signed_on": order["signed_on"],
    }


def search_policy(signed_on: str) -> dict[str, object]:
    """只读工具：根据签收日期返回适用规则编号与原文。"""
    signed_date = date.fromisoformat(signed_on)
    p2_effective = date.fromisoformat(str(POLICIES["P2"]["effective_from"]))
    policy_key = "P2" if signed_date >= p2_effective else "P1"
    policy = POLICIES[policy_key]
    return {
        "policy_id": policy["policy_id"],
        "window_days": policy["window_days"],
        "text": policy["text"],
    }
