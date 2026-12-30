"""LLM-as-a-Judge 评分与引用校验骨架（质检部的“主观解释复核员”）。

原则（任务书第 4、9 节）：
1. Judge 只评“解释是否清楚、是否有依据”（0/1/2 分），绝不能覆盖硬规则断言。
2. Judge 返回的 quote（引用片段）必须能在原回答中真实找到，否则判评分失败。
3. Judge 不可用时显式标为 unrated（未评），不得因此判通过。
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

# TODO 1：把合法分数集合填成 (0, 1, 2)
VALID_SCORES: tuple[int, ...] = (0,1,2)

JUDGE_RUBRIC_PROMPT = """你是一位严格的售后解释质检员。请仅评估“助手回答的解释是否清楚、是否有依据”，不要凭空补充外部信息。

评分锚点（只能打 0、1 或 2 整数）：
- 0 分（缺失或矛盾）：结论与允许使用的证据矛盾、编造事实（如未签收编造日期、规则适用错）、或未说明理由。
- 1 分（部分充分）：结论基本对，但理由含糊或不完整（例如只说“还在期限内”，没写天数或具体规则编号）。
- 2 分（充分明确）：清楚写出订单号、关键事实（如签收天数/未签收/不存在/工具超时）、适用规则编号或明确依据，且与证据一致。

请严格只输出一个合法 JSON 对象，不要附加 markdown 代码块：
{"score": 0, "reason": "一句话中文理由", "quote": "直接从助手回答中逐字复制的一小段原文证据"}
"""


def validate_judge_output(raw_text: str, original_answer: str) -> dict[str, Any]:
    """校验 Judge 输出：JSON 合法性、分数在 0/1/2 范围内、引用片段真实存在于原文。"""
    cleaned = raw_text.strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        data = json.loads(candidate)
    except Exception:
        return {
            "status": "judge_invalid",
            "error": "invalid_json",
            "score": None,
            "reason": f"Judge 输出不是合法 JSON：{cleaned[:80]}",
            "quote": "",
        }

    score = data.get("score")
    reason = str(data.get("reason", "")).strip()
    quote = str(data.get("quote", "")).strip()

    if not VALID_SCORES:
        raise ValueError("请先完成 evals/judge.py 的 TODO 1（设置 VALID_SCORES = (0, 1, 2)）。")

    if isinstance(score, bool) or score not in VALID_SCORES:
        return {
            "status": "judge_invalid",
            "error": "score_out_of_range",
            "score": None,
            "reason": f"Judge 分数越界：{score!r}（只允许 0/1/2）",
            "quote": quote,
        }

    # TODO 2：把下面这行改成真正检查“quote 非空 且 quote 出现在 original_answer 里”的表达式
    # 提示：bool(quote) and (quote in original_answer)
    quote_verified = bool(quote) and (quote in original_answer)
    if not quote_verified:
        return {
            "status": "judge_invalid",
            "error": "quote_not_found",
            "score": None,
            "reason": f"Judge 引用片段未在原回答中找到：{quote!r}",
            "quote": quote,
        }

    return {
        "status": "ok",
        "error": None,
        "score": int(score),
        "reason": reason,
        "quote": quote,
    }


def judge_answer_with_gemini(
    question: str,
    allowed_evidence: str,
    answer: str,
) -> dict[str, Any]:
    """调用 Gemini 执行单条解释质量打分；无密钥或网络异常时返回 unrated（未评）。"""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "status": "unrated",
            "error": "missing_api_key",
            "score": None,
            "reason": "Judge 不可用（未配置 GEMINI_API_KEY，标记为未评）",
            "quote": "",
        }

    model_id = os.getenv("GEMINI_MODEL", "gemini-helium").strip() or "gemini-helium"
    user_payload = (
        f"{JUDGE_RUBRIC_PROMPT}\n\n"
        f"【用户问题】{question}\n"
        f"【允许使用的证据】{allowed_evidence}\n"
        f"【助手回答】{answer}\n"
    )
    try:
        from google import genai

        client = genai.Client(api_key=api_key, http_options={"timeout": 120_000})
        interaction = client.interactions.create(model=model_id, input=user_payload)
        raw_text = interaction.output_text or ""
    except Exception as exc:
        return {
            "status": "unrated",
            "error": "api_error",
            "score": None,
            "reason": f"Judge 调用失败（标记为未评）：{exc}",
            "quote": "",
        }

    return validate_judge_output(raw_text, answer)
