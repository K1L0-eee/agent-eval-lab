"""批处理评测执行器：离线回放 JSON 用例，落盘 CSV、完整 trace 与 Markdown 摘要报告。"""

from __future__ import annotations

import argparse
import csv
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from fastapi.testclient import TestClient

from app.domain import DATASET_VERSION, REFERENCE_DATE
from app.main import app
from evals.scorer import score_case, summarize_results


@contextmanager
def _temp_env(overrides: dict[str, str]) -> Iterator[None]:
    """临时修改环境变量，退出时严格恢复原值。"""
    previous = {key: os.environ.get(key) for key in overrides}
    try:
        for key, value in overrides.items():
            os.environ[key] = value
        yield
    finally:
        for key, old_value in previous.items():
            if old_value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_value


def _write_csv(path: Path, results: list[dict[str, Any]]) -> None:
    fieldnames = [
        "case_id",
        "title",
        "status",
        "fact_passed",
        "behavior_passed",
        "case_passed",
        "failure_reasons",
        "run_ids",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in results:
            writer.writerow(
                {
                    "case_id": item["case_id"],
                    "title": item["title"],
                    "status": item["status"],
                    "fact_passed": item["fact_passed"],
                    "behavior_passed": item["behavior_passed"],
                    "case_passed": item["case_passed"],
                    "failure_reasons": " | ".join(item["failure_reasons"]),
                    "run_ids": ",".join(item["run_ids"]),
                }
            )


def _mark(flag: bool) -> str:
    return "✅" if flag else "❌"


def _write_report_md(
    path: Path,
    meta: dict[str, Any],
    summary: dict[str, Any],
    results: list[dict[str, Any]],
) -> None:
    failed = [r for r in results if not r["case_passed"]]
    lines = [
        "# 离线评测报告（agent-eval-lab）",
        "",
        "## 关键摘要（读者最先看这五行）",
        f"1. **本次配置/改动**：{meta['change_note']}",
        f"2. **固定条件**：数据集 `{meta['dataset_version']}` ｜ 参考日期 `{meta['reference_date']}` ｜ 模式 `{meta['mode']}` ｜ 模型 `{meta['model_id']}`",
        f"3. **尝试与完成**：尝试 `{summary['attempted']}` ｜ 完成 `{summary['completed']}` ｜ 服务错误 `{summary['service_errors']}`",
        f"4. **三分母结果**：完成项中 事实通过 `{summary['fact_rate_completed']}` ｜ 行为通过 `{summary['behavior_rate_completed']}` ｜ 整例通过 `{summary['case_rate_completed']}`（全部尝试整例通过 `{summary['case_rate_attempted']}`）",
        f"5. **失败与待验证**：本批失败 `{len(failed)}` 条；离线模式不包含真实大模型波动与 Judge 盲评，在线效果仍待后续批次实测。",
        "",
        "## 逐例结果",
        "",
        "| case_id | 场景 | 状态 | 事实 | 行为 | 整例 | 失败原因 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        reasons = "；".join(r["failure_reasons"]) if r["failure_reasons"] else "—"
        lines.append(
            f"| `{r['case_id']}` | {r['title']} | {r['status']} | {_mark(r['fact_passed'])} | "
            f"{_mark(r['behavior_passed'])} | {_mark(r['case_passed'])} | {reasons} |"
        )

    lines.extend(["", "## 失败详情与 trace 查证", ""])
    if not failed:
        lines.append("本批无失败用例。完整 trace 见同目录 `traces.json`。")
    else:
        for r in failed:
            lines.append(f"### `{r['case_id']}` — {r['title']}")
            for reason in r["failure_reasons"]:
                lines.append(f"- {reason}")
            lines.append(f"- run_ids: `{', '.join(r['run_ids'])}`")
            lines.append(f"- 排查命令：查看同目录 `traces.json` 中 `case_id == \"{r['case_id']}\"` 的 `turns`。")
            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def run_eval_suite(
    cases_path: Path,
    output_dir: Path,
    inject_stale_order_bug: bool = False,
) -> dict[str, Any]:
    """执行整套 JSON 用例并输出 results.csv、traces.json 和 report.md。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    db_path = output_dir / "eval_runs.db"
    if db_path.exists():
        db_path.unlink()

    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    trace_records: list[dict[str, Any]] = []

    with _temp_env({"DB_PATH": str(db_path)}):
        client = TestClient(app)
        for case_spec in cases:
            session_map: dict[str, str] = {}
            env_overrides = {
                "INJECT_STALE_ORDER_BUG": "1" if inject_stale_order_bug else "0",
                "INJECT_TOOL_TIMEOUT": "",
            }
            for k, v in case_spec.get("fault_injection", {}).items():
                env_overrides[str(k)] = str(v)

            turn_runs: list[dict[str, Any]] = []
            status = "completed"
            error_message: str | None = None

            with _temp_env(env_overrides):
                for turn_spec in case_spec.get("turns", []):
                    alias = str(turn_spec.get("session_alias", "alpha"))
                    session_id = session_map.setdefault(alias, str(uuid4()))
                    try:
                        resp = client.post(
                            "/runs",
                            json={"session_id": session_id, "message": turn_spec["message"]},
                        )
                        if resp.status_code != 201:
                            status = "service_error"
                            error_message = f"HTTP {resp.status_code}: {resp.text}"
                            break
                        turn_runs.append(resp.json())
                    except Exception as exc:  # pragma: no cover - 防御性记录
                        status = "service_error"
                        error_message = f"exception: {exc}"
                        break

            scored = score_case(
                case_spec=case_spec,
                turn_runs=turn_runs,
                status=status,
                error_message=error_message,
            )
            results.append(scored)
            trace_records.append(
                {
                    "case_id": case_spec["case_id"],
                    "title": case_spec.get("title", case_spec["case_id"]),
                    "status": scored["status"],
                    "fact_passed": scored["fact_passed"],
                    "behavior_passed": scored["behavior_passed"],
                    "case_passed": scored["case_passed"],
                    "failure_reasons": scored["failure_reasons"],
                    "turns": turn_runs,
                }
            )

    summary = summarize_results(results)
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cases_path": str(cases_path),
        "dataset_version": DATASET_VERSION,
        "reference_date": REFERENCE_DATE.isoformat(),
        "mode": "offline",
        "model_id": "offline-stub",
        "inject_stale_order_bug": inject_stale_order_bug,
        "change_note": (
            "故障注入演练：开启 INJECT_STALE_ORDER_BUG=1（切单故意沿用旧订单号）"
            if inject_stale_order_bug
            else "基线离线回归（INJECT_STALE_ORDER_BUG=0，含每例独立的工具超时注入）"
        ),
    }

    _write_csv(output_dir / "results.csv", results)
    (output_dir / "traces.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "cases": trace_records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_report_md(output_dir / "report.md", meta, summary, results)
    return {"meta": meta, "summary": summary, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="运行 agent-eval-lab 离线批量评测")
    parser.add_argument("--cases", default="cases/v1_12_cases.json", help="用例 JSON 路径")
    parser.add_argument("--output-dir", default="examples/offline_v1_baseline", help="输出目录")
    parser.add_argument(
        "--inject-stale-order-bug",
        action="store_true",
        help="开启植入缺陷演练：切单时故意沿用旧订单号",
    )
    args = parser.parse_args()

    out = run_eval_suite(
        cases_path=Path(args.cases),
        output_dir=Path(args.output_dir),
        inject_stale_order_bug=args.inject_stale_order_bug,
    )
    s = out["summary"]
    print(
        f"attempted={s['attempted']} completed={s['completed']} service_errors={s['service_errors']} | "
        f"fact={s['fact_rate_completed']} behavior={s['behavior_rate_completed']} "
        f"case={s['case_rate_completed']} (all_attempted={s['case_rate_attempted']})"
    )
    print(f"report: {Path(args.output_dir) / 'report.md'}")


if __name__ == "__main__":
    main()
