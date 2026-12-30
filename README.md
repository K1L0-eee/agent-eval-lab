# 售后查询 Agent 与自动化回归评测台（agent-eval-lab）

面向虚构售后退货查询场景的 **Agent 应用 + 自动化回归评测台**。支持多轮会话隔离、工具调用 `trace` 记录、故障注入演练、规则评分器（三分母 + 反例自测）、LLM-as-a-Judge 盲评对照与 A/B 版本逐例回归对比。

- **验证环境**：Windows + Python 3.11.9
- **在线模式已验证 SDK 与模型**：`google-genai 3.12.0` + `gemini-helium`（离线模式完全无需 API 密钥）

---

## 快速入口（首页三件事）

### 1. 一条离线启动路径（Windows PowerShell）

```powershell
Set-Location z:\造纸游戏相关\agent-eval-lab
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

启动后访问：
- 轻量网页（输入消息、看回答、展开 `trace`、点击新会话）：`http://127.0.0.1:8001/`
- FastAPI 交互式接口文档：`http://127.0.0.1:8001/docs`

### 2. 一条离线评测命令 & 分层测试命令

```powershell
# 1) 跑 12 场景离线基线评测（输出 report.md / results.csv / traces.json）
.\.venv\Scripts\python.exe -m evals.runner --cases cases/v1_12_cases.json --output-dir examples/offline_v1_baseline

# 2) 跑故障注入演练（明确标注为植入缺陷：切单故意沿用旧订单号）
.\.venv\Scripts\python.exe -m evals.runner --cases cases/v1_12_cases.json --output-dir examples/offline_v1_fault_demo --inject-stale-order-bug

# 3) 按 case_id 对齐输出 A/B 逐例回归对比
.\.venv\Scripts\python.exe -m evals.compare --a examples/offline_v1_fault_demo/results.csv --b examples/offline_v1_baseline/results.csv --out examples/ab_comparison.md

# 4) 默认离线单元测试（无需手动启动 uvicorn）
.\.venv\Scripts\python.exe -m pytest -v

# 5) live 接口黑盒测试（需先启动 8001 端口服务）
.\.venv\Scripts\python.exe -m pytest tests/live -v
```

### 3. 最新离线评测结果与报告入口

| 版本 | 尝试 / 完成 / 服务错误 | 事实通过 | 行为通过 | 整例通过 | 报告 |
|---|---|---|---|---|---|
| 故障演练版（`INJECT_STALE_ORDER_BUG=1`） | `12 / 12 / 0` | `11/12` | `10/12` | `10/12` | [report.md](examples/offline_v1_fault_demo/report.md) |
| 修复/基线版（`INJECT_STALE_ORDER_BUG=0`） | `12 / 12 / 0` | `12/12` | `12/12` | `12/12` | [report.md](examples/offline_v1_baseline/report.md) |

- **失败详情与版本对比**：[ab_comparison.md](examples/ab_comparison.md)（`improved=2`: `same_outcome_wrong_target_e500`、`switch_order_a100_to_b200`；`regressed=0`）
- **真实模型 Judge 盲评对照**：[blind_vs_judge_report.md](examples/blind_vs_judge_report.md)（`gemini-helium` 实测：尝试 6、完成 3 且与人工 `3/3` 一致、3 条因代理波动记为 `unrated`）
- **自然发现并修复的评分器 Bug**：初版 `"不可退" in answer` 误伤了引用规则 P2 原文（“第 8 天起不可退”）的 5 条可退用例（`12/12 -> 7/12`），修复为仅检查 `依据：` 之前的结论正文（见 `evals/scorer.py`）。

---

## 目录说明

- `app/`：`main.py`（FastAPI 入口 + 静态页）、`domain.py`（合成订单 `A100`–`F600`、规则 `P1`/`P2`、日期计算与工具超时注入）、`agent.py`（离线替身与 `trace`）、`online_agent.py`（Gemini Interactions API 工具调用）、`storage.py`（`sqlite3` 会话隔离持久化）、`static/index.html`（轻量原生网页）
- `cases/`：`v1_12_cases.json`（12 个命名评测场景）、`my_extra_cases.json`（`F600` 扩充练习）
- `evals/`：`scorer.py`（规则评分器）、`runner.py`（批处理执行器）、`judge.py`（LLM-as-a-Judge 与引用校验）、`blind_eval.py`（盲评表导出）、`compare.py`（A/B 版本对比）
- `tests/`：`unit/`（离线默认测试，含伪 trace 反例自测）、`live/`（需启动服务的黑盒接口测试）
- `examples/`：脱敏基线报告、故障演练报告、A/B 对比与盲评对照记录
