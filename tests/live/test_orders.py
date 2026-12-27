from uuid import uuid4

import pytest
import requests

#数据驱动测试
@pytest.mark.parametrize(
    "order_id, message, expected_outcome",  # ① 参数名（必须和下面函数括号里一模一样）
    [
        ("A100", "A100 能退吗？", "eligible"),    # ② 第 1 组数据：第 7 天边界，可退
        ("B200", "B200 能退吗？", "ineligible"),  # ③ 第 2 组数据：第 8 天边界，不可退
    ],
)

#自动发一次查询 → 检查回答对不对 → 再拿回执单号回查一次，确认真的存进数据库了
def test_order_at_return_boundary(order_id, message, expected_outcome):
    base_url = "http://127.0.0.1:8001"
    # 每次跑都用新的 uuid4()，保证 A100 和 B200 互不串会话                                    
    payload = {"session_id": str(uuid4()), "message": message}
    response = requests.post(f"{base_url}/runs", json=payload, timeout=5)

    assert response.status_code == 201, response.text
    run = response.json()
    assert run["outcome"] == expected_outcome, run
    assert len(run["trace"]) >= 1, run
    assert run["trace"][0]["args"]["order_id"] == order_id, run

    saved = requests.get(f"{base_url}/runs/{run['run_id']}", timeout=5)
    assert saved.status_code == 200, saved.text
    assert saved.json()["outcome"] == expected_outcome

def test_switch_order_a100_to_b200():
    base_url = "http://127.0.0.1:8001"
    session_id = str(uuid4())  # ① 整个函数只生成这一次，两轮共用

    # ② 第 1 轮：查 A100
    r1 = requests.post(
        f"{base_url}/runs",
        json={"session_id": session_id, "message": "A100 能退吗？"},
        timeout=5,
    )
    assert r1.status_code == 201, r1.text
    run1 = r1.json()
    assert run1["outcome"] == "eligible", run1
    assert run1["trace"][0]["args"]["order_id"] == "A100", run1

    # ③ 第 2 轮：复用同一个 session_id，只改 message
    r2 = requests.post(
        f"{base_url}/runs",
        json={"session_id": session_id, "message": "改查 B200 呢？"},
        timeout=5,
    )
    assert r2.status_code == 201, r2.text
    run2 = r2.json()
    assert run2["outcome"] == "ineligible", run2
    assert run2["trace"][0]["args"]["order_id"] == "B200", run2

    # ④ 最后用第 1 轮的 run1["run_id"] 回查，确认第 1 轮历史没被第 2 轮覆盖
    saved1 = requests.get(f"{base_url}/runs/{run1['run_id']}", timeout=5)
    assert saved1.status_code == 200, saved1.text
    assert saved1.json()["outcome"] == "eligible"

