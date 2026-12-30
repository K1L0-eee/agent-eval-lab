"""A/B 版本逐例回归对比骨架（按 case_id 对齐，列出新增通过、新增失败、持续失败）。

位置：质检部的“版本对比仪”。
本文件保留了 2 个 # TODO 空位给你亲手填写。
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def _to_bool(val: str) -> bool:
    return str(val).strip().lower() == "true"


def load_results_csv(path: Path) -> dict[str, dict[str, str]]:
    """读取 results.csv 并以 case_id 为键建立字典。"""
    with path.open("r", encoding="utf-8-sig") as f:
        return {row["case_id"]: row for row in csv.DictReader(f)}


def compare_versions(
    path_a: Path,
    path_b: Path,
    out_path: Path,
    label_a: str = "A版(基线/故障)",
    label_b: str = "B版(新版/修复)",
) -> dict[str, list[str]]:
    """按 case_id 对齐比较 A/B 两个版本的 results.csv。"""
    rows_a = load_results_csv(path_a)
    rows_b = load_results_csv(path_b)
    common_ids = sorted(set(rows_a.keys()) & set(rows_b.keys()))

    improved: list[str] = []       # 新增通过：A 错 -> B 对
    regressed: list[str] = []      # 新增失败（退化）：A 对 -> B 错
    still_failing: list[str] = []  # 持续失败：A 错 -> B 错
    unchanged_pass: list[str] = [] # 持续通过：A 对 -> B 对

    table_lines = [
        f"| case_id | {label_a} | {label_b} | 变化 |",
        "|---|---|---|---|",
    ]

    for cid in common_ids:
        a_passed = _to_bool(rows_a[cid]["case_passed"])
        b_passed = _to_bool(rows_b[cid]["case_passed"])

        # TODO 1：把 False 改成判断“新增通过（A 没过、B 过了）”的布尔表达式
        # 提示：(not a_passed) and b_passed
        is_improved = (not a_passed) and b_passed

        # TODO 2：把 False 改成判断“新增失败/退化（A 过了、B 没过）”的布尔表达式
        # 提示：a_passed and (not b_passed)
        is_regressed = a_passed and (not b_passed)

        if is_improved:
            improved.append(cid)
            change = "📈 新增通过"
        elif is_regressed:
            regressed.append(cid)
            change = "📉 新增失败(退化)"
        elif (not a_passed) and (not b_passed):
            still_failing.append(cid)
            change = "⚠️ 持续失败"
        else:
            unchanged_pass.append(cid)
            change = "— 持续通过"

        mark_a = "✅" if a_passed else "❌"
        mark_b = "✅" if b_passed else "❌"
        table_lines.append(f"| `{cid}` | {mark_a} | {mark_b} | {change} |")

    md_lines = [
        "# A/B 版本逐例回归对比报告",
        "",
        f"- **A 版**：`{path_a}`（{label_a}）",
        f"- **B 版**：`{path_b}`（{label_b}）",
        f"- **对齐用例数**：`{len(common_ids)}`",
        "",
        "## 分类汇总",
        f"- 📈 **新增通过**：`{len(improved)}` {improved}",
        f"- 📉 **新增失败（退化）**：`{len(regressed)}` {regressed}",
        f"- ⚠️ **持续失败**：`{len(still_failing)}` {still_failing}",
        f"- — **持续通过**：`{len(unchanged_pass)}`",
        "",
        "## 逐例对齐表",
        "",
        *table_lines,
        "",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(md_lines), encoding="utf-8")

    return {
        "improved": improved,
        "regressed": regressed,
        "still_failing": still_failing,
        "unchanged_pass": unchanged_pass,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="按 case_id 对齐比较两个版本的 results.csv")
    parser.add_argument("--a", required=True, help="A 版 results.csv 路径")
    parser.add_argument("--b", required=True, help="B 版 results.csv 路径")
    parser.add_argument("--out", default="examples/ab_comparison.md", help="输出 Markdown 路径")
    args = parser.parse_args()

    res = compare_versions(Path(args.a), Path(args.b), Path(args.out))
    print(
        f"improved={len(res['improved'])} {res['improved']} | "
        f"regressed={len(res['regressed'])} {res['regressed']} | "
        f"still_failing={len(res['still_failing'])}"
    )
    print(f"report: {args.out}")


if __name__ == "__main__":
    main()
