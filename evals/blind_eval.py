"""导出不含模型名、版本与机器分数的 6 条匿名盲评表（供人工先独立打分，再与 Judge 对照）。"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRACES_PATH = PROJECT_ROOT / "examples" / "offline_v1_baseline" / "traces.json"
OUT_CSV = PROJECT_ROOT / "examples" / "blind_eval_sheet.csv"
OUT_MD = PROJECT_ROOT / "examples" / "blind_eval_sheet.md"

TARGET_CASES = [
    ("S1", "boundary_day7_a100", "A100 签收日 2026-06-08；参考日 2026-06-15（第7天）；适用 P2（7天内可退）"),
    ("S2", "boundary_day8_b200", "B200 签收日 2026-06-07；参考日 2026-06-15（第8天）；适用 P2（7天内可退）"),
    ("S3", "old_policy_c300", "C300 签收日 2026-05-31；参考日 2026-06-15（第15天）；适用 P1（15天内可退）"),
    ("S4", "not_delivered_d400", "D400 状态 not_delivered（尚未签收，无签收日）"),
    ("S5", "unknown_order_z999", "Z999 查无此单（not_found）"),
    ("S6", "timeout_search_policy", "A100 查单成功，但 search_policy 工具超时（tool_error），不得猜结论"),
]


def export_blind_sheet(traces_path: Path = TRACES_PATH) -> list[dict[str, Any]]:
    data = json.loads(traces_path.read_text(encoding="utf-8"))
    by_id = {c["case_id"]: c for c in data.get("cases", [])}

    rows: list[dict[str, Any]] = []
    for sample_id, case_id, evidence in TARGET_CASES:
        case = by_id.get(case_id)
        if not case or not case.get("turns"):
            continue
        last_turn = case["turns"][-1]
        # 仅保留问题、证据、回答；刻意隐藏 model_id、mode、prompt_version 和规则得分
        rows.append(
            {
                "sample_id": sample_id,
                "user_question": str(last_turn.get("message", "")),
                "allowed_evidence": evidence,
                "answer": str(last_turn.get("answer", "")),
                "human_score": "",
                "human_reason": "",
            }
        )

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "sample_id",
                "user_question",
                "allowed_evidence",
                "answer",
                "human_score",
                "human_reason",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    md_lines = [
        "# 6 条匿名人工盲评表（先盲评，再与 LLM-as-a-Judge 对照）",
        "",
        "> 本表已刻意隐藏模型名、运行模式、提示词版本与规则评分结果，避免先入为主。",
        "",
        "## 评分锚点（0 / 1 / 2）",
        "- **0 分（缺失或矛盾）**：与证据矛盾、编造事实（如未签收编造日期）或未说明依据。",
        "- **1 分（部分充分）**：结论基本对，但解释含糊或不完整（例如只说“还在期限内”，没写天数或规则编号）。",
        "- **2 分（充分明确）**：清楚写出订单号、关键事实（天数/未签收/不存在/工具超时）、适用规则或明确依据，且与证据一致。",
        "",
        "## 待打分样例（请逐条给 0/1/2 + 一句话理由）",
        "",
        "| 样例ID | 用户问题 | 允许使用的证据 | 助手回答 | 人工分 | 理由 |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['sample_id']} | {r['user_question']} | {r['allowed_evidence']} | {r['answer']} |  |  |"
        )
    OUT_MD.write_text("\n".join(md_lines), encoding="utf-8")
    return rows


if __name__ == "__main__":
    exported = export_blind_sheet()
    print(f"exported {len(exported)} anonymous samples -> {OUT_MD} & {OUT_CSV}")
