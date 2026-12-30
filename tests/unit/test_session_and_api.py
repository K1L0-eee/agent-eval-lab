"""离线默认测试集：使用 TestClient 与 tmp_path 临时库，无需手动启动服务。"""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.domain import REFERENCE_DATE, calculate_days_since_signed
from app.main import app


def test_calculate_days_boundary() -> None:
    """独立日期计算函数边界验证：A100=7天，B200=8天。"""
    assert calculate_days_since_signed(date(2026, 6, 8), REFERENCE_DATE) == 7
    assert calculate_days_since_signed(date(2026, 6, 7), REFERENCE_DATE) == 8


def test_switch_order_in_same_session(monkeypatch, tmp_path) -> None:
    """同会话切单：A100 -> 改查 B200 呢？第二轮必须查 B200，且历史记录不被覆盖。"""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_switch.db"))
    monkeypatch.setenv("INJECT_STALE_ORDER_BUG", "0")
    client = TestClient(app)

    r1 = client.post("/runs", json={"session_id": "s-switch", "message": "A100 能退吗？"})
    assert r1.status_code == 201, r1.text
    run1 = r1.json()
    assert run1["outcome"] == "eligible"
    assert run1["trace"][0]["args"]["order_id"] == "A100"

    r2 = client.post("/runs", json={"session_id": "s-switch", "message": "改查 B200 呢？"})
    assert r2.status_code == 201, r2.text
    run2 = r2.json()
    assert run2["run_id"] != run1["run_id"]
    assert run2["outcome"] == "ineligible"
    assert run2["trace"][0]["args"]["order_id"] == "B200"
    assert "policy_id=P2" in run2["trace"][1]["summary"]

    # 回查第一轮记录，确认未被覆盖
    saved1 = client.get(f"/runs/{run1['run_id']}")
    assert saved1.status_code == 200
    assert saved1.json()["outcome"] == "eligible"
    assert saved1.json()["trace"][0]["args"]["order_id"] == "A100"


def test_session_isolation_interleaved(monkeypatch, tmp_path) -> None:
    """会话交错隔离：甲查 A100、乙查 B200、甲追问“那是第几天？”，甲不得混入 B200。"""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_iso.db"))
    monkeypatch.setenv("INJECT_STALE_ORDER_BUG", "0")
    client = TestClient(app)

    r_a1 = client.post("/runs", json={"session_id": "session-a", "message": "A100 能退吗？"})
    assert r_a1.status_code == 201
    assert r_a1.json()["outcome"] == "eligible"

    r_b1 = client.post("/runs", json={"session_id": "session-b", "message": "B200 能退吗？"})
    assert r_b1.status_code == 201
    assert r_b1.json()["outcome"] == "ineligible"

    r_a2 = client.post("/runs", json={"session_id": "session-a", "message": "那是第几天？"})
    assert r_a2.status_code == 201
    run_a2 = r_a2.json()
    assert run_a2["trace"][0]["args"]["order_id"] == "A100"
    assert run_a2["outcome"] == "eligible"
    assert "第 7 天" in run_a2["answer"]


def test_fault_injection_stale_order_demo(monkeypatch, tmp_path) -> None:
    """植入缺陷演练：开启 INJECT_STALE_ORDER_BUG=1 时，切单错误沿用旧订单号 A100。"""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_fault.db"))
    monkeypatch.setenv("INJECT_STALE_ORDER_BUG", "1")
    client = TestClient(app)

    r1 = client.post("/runs", json={"session_id": "s-fault", "message": "A100 能退吗？"})
    assert r1.status_code == 201
    assert r1.json()["outcome"] == "eligible"

    r2 = client.post("/runs", json={"session_id": "s-fault", "message": "改查 B200 呢？"})
    assert r2.status_code == 201
    run2 = r2.json()
    assert run2["trace"][0]["args"]["order_id"] == "A100"
    assert run2["outcome"] == "eligible"


def test_chinese_adjacent_order_id_no_space(monkeypatch, tmp_path) -> None:
    """回归测试（用户手动探索发现的真实 Bug）：中文紧贴订单号无空格时也能正确识别。"""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_nospace.db"))
    monkeypatch.setenv("INJECT_STALE_ORDER_BUG", "0")
    client = TestClient(app)

    r1 = client.post("/runs", json={"session_id": "s-nospace", "message": "A100能退吗"})
    assert r1.status_code == 201
    assert r1.json()["outcome"] == "eligible"
    assert r1.json()["trace"][0]["args"]["order_id"] == "A100"

    r2 = client.post("/runs", json={"session_id": "s-nospace", "message": "改查B200呢"})
    assert r2.status_code == 201
    assert r2.json()["outcome"] == "ineligible"
    assert r2.json()["trace"][0]["args"]["order_id"] == "B200"

def test_unknown_order_offline(monkeypatch, tmp_path) -> None:
    """离线测试：未知订单 Z999 返回 201 且 outcome 为 not_found。"""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_unknown.db"))
    monkeypatch.setenv("INJECT_STALE_ORDER_BUG", "0")
    client = TestClient(app)

    r = client.post("/runs", json={"session_id": "s-unknown", "message": "Z999 能退吗？"})
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["outcome"] == "not_found", run
    assert run["trace"][0]["args"]["order_id"] == "Z999", run