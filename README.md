# 售后查询 Agent 与自动化回归评测台（agent-eval-lab）

当前阶段：**第一天下午（多轮会话切单、会话隔离、故障注入开关、离线默认测试集分离）**。
离线模式完全不需要任何 API 密钥。

## 1. 创建虚拟环境并安装依赖（Windows PowerShell）

```powershell
Set-Location z:\造纸游戏相关\agent-eval-lab
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 2. 启动服务（8001 端口避开本地 8000 占用）

```powershell
Set-Location z:\造纸游戏相关\agent-eval-lab
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

启动后访问交互式文档：`http://127.0.0.1:8001/docs`

## 3. 测试命令（离线默认测试 vs live 黑盒测试）

- **默认离线单元测试**（无需先启动 uvicorn，`pytest.ini` 默认指向 `tests/unit`）：
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **live 接口黑盒测试**（需先启动 8001 端口服务）：
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/live -v
  ```
- **故障注入演练**（演示切单仍沿用旧订单号，属于明确标注的植入缺陷）：
  ```powershell
  $env:INJECT_STALE_ORDER_BUG="1"; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
  ```

## 4. 本批状态清单

- 已完成：
  - `app/domain.py`（A100/B200 与 P1/P2 规则、独立日期计算函数）
  - `app/storage.py`（SQLite 持久化 + `list_session_runs` 按会话隔离查询）
  - `app/agent.py`（离线确定性替身 + 同会话多轮切单/追问 + `INJECT_STALE_ORDER_BUG` 故障演练开关）
  - `app/main.py`（`POST /runs` 201、`GET /runs/{run_id}` 200/404、空白/缺参 422）
  - `pytest.ini` + `tests/unit/test_session_and_api.py`（4 条离线测试全部绿灯）
- 待你验收：实验 B 进阶（参数化 + 独立多轮切单测试 + 故障注入抓红灯并解释）→ 实验 C（Git 分支 / diff / 提交 / PR 演练）。
