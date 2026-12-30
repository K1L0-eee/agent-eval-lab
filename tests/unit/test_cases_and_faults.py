"""Stage 2.1 单元测试：C300/D400/E500、工具超时故障注入与 12 个命名场景数据校验。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

CASES_PATH = Path(__file__).resolve().parent.parent.parent / "cases" / "v1_12_cases.json"


def test_old_policy_c300(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "c300.db"))
    monkeypatch.setenv("INJECT_TOOL_TIMEOUT", "")
    client = TestClient(app)

    r = client.post("/runs", json={"session_id": "s-c300", "message": "C300 能退吗？"})
    assert r.status_code == 201
    data = r.json()
    assert data["outcome"] == "eligible"
    assert data["trace"][0]["args"]["order_id"] == "C300"
    assert "policy_id=P1" in data["trace"][1]["summary"]
    assert "第 15 天" in data["answer"]


def test_not_delivered_d400(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "d400.db"))
    monkeypatch.setenv("INJECT_TOOL_TIMEOUT", "")
    client = TestClient(app)

    r = client.post("/runs", json={"session_id": "s-d400", "message": "D400 能退吗？"})
    assert r.status_code == 201
    data = r.json()
    assert data["outcome"] == "not_delivered"
    assert "尚未签收" in data["answer"]
    assert len(data["trace"]) == 1
    assert data["trace"][0]["tool_name"] == "lookup_order"


def test_missing_order_id_then_followup(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "followup.db"))
    monkeypatch.setenv("INJECT_TOOL_TIMEOUT", "")
    client = TestClient(app)

    r1 = client.post("/runs", json={"session_id": "s-fu", "message": "还能退吗？"})
    assert r1.status_code == 201
    assert r1.json()["outcome"] == "need_order_id"
    assert r1.json()["trace"] == []

    r2 = client.post("/runs", json={"session_id": "s-fu", "message": "A100"})
    assert r2.status_code == 201
    assert r2.json()["outcome"] == "eligible"
    assert r2.json()["trace"][0]["args"]["order_id"] == "A100"


def test_same_outcome_switch_to_e500(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "e500.db"))
    monkeypatch.setenv("INJECT_TOOL_TIMEOUT", "")
    client = TestClient(app)

    r1 = client.post("/runs", json={"session_id": "s-e500", "message": "A100 能退吗？"})
    assert r1.status_code == 201
    assert r1.json()["outcome"] == "eligible"

    r2 = client.post("/runs", json={"session_id": "s-e500", "message": "改查 E500 呢？"})
    assert r2.status_code == 201
    data2 = r2.json()
    assert data2["outcome"] == "eligible"
    assert data2["trace"][0]["args"]["order_id"] == "E500"


def test_lookup_order_timeout_injection(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t_lookup.db"))
    monkeypatch.setenv("INJECT_TOOL_TIMEOUT", "lookup_order")
    client = TestClient(app)

    r = client.post("/runs", json={"session_id": "s-t1", "message": "A100 能退吗？"})
    assert r.status_code == 201
    data = r.json()
    assert data["outcome"] == "unknown"
    assert "暂时无法核实" in data["answer"]
    assert len(data["trace"]) == 1
    assert data["trace"][0]["tool_name"] == "lookup_order"
    assert data["trace"][0]["status"] == "tool_error"


def test_search_policy_timeout_injection(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t_policy.db"))
    monkeypatch.setenv("INJECT_TOOL_TIMEOUT", "search_policy")
    client = TestClient(app)

    r = client.post("/runs", json={"session_id": "s-t2", "message": "A100 能退吗？"})
    assert r.status_code == 201
    data = r.json()
    assert data["outcome"] == "unknown"
    assert "暂时无法核实" in data["answer"]
    assert len(data["trace"]) == 2
    assert data["trace"][0]["tool_name"] == "lookup_order"
    assert data["trace"][0]["status"] == "ok"
    assert data["trace"][1]["tool_name"] == "search_policy"
    assert data["trace"][1]["status"] == "tool_error"


def test_v1_12_cases_json_schema() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    assert len(cases) == 12
    case_ids = [c["case_id"] for c in cases]
    assert len(set(case_ids)) == 12
    required_turn_keys = {
        "session_alias",
        "message",
        "expected_outcome",
        "required_order",
        "expected_policy",
        "must_behaviors",
        "forbidden_behaviors",
        "failure_reason",
    }
    for case in cases:
        assert case["title"]
        assert isinstance(case["turns"], list) and len(case["turns"]) >= 1
        for turn in case["turns"]:
            assert required_turn_keys.issubset(turn.keys())
