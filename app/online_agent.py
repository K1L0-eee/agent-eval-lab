"""在线 Gemini Agent 骨架（Interactions API 工具调用版）。

位置：门店的“升级版客服大脑”。
本文件保留了 3 个 # TODO 空位给你亲手填写，其余样板代码已就绪。
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

from app.agent import _execute_tool
from app.domain import DATASET_VERSION, REFERENCE_DATE, lookup_order, search_policy

# TODO 1：把默认模型名改成官方推荐的快速通用模型 "gemini-helium"
DEFAULT_MODEL = "gemini-helium"
MAX_TOOL_ROUNDS = 4
ALLOWED_OUTCOMES = {
    "eligible",
    "ineligible",
    "need_order_id",
    "not_found",
    "not_delivered",
    "unknown",
}

PROMPT_A = (
    f"你是合成测试用的售后退货查询助手。固定参考日期为 {REFERENCE_DATE.isoformat()}（上海本地自然日）。\n"
    "请使用提供的只读工具核实订单和适用规则：\n"
    "1. 如果用户没有提供订单号，且历史对话中也无法唯一确定订单号，不要猜测或调用 lookup_order，直接追问订单号（outcome=need_order_id）。\n"
    "2. 若查到订单已签收，必须继续调用 search_policy(signed_on) 获取规则原文再计算天数并作判断。\n"
    "3. 未签收返回 not_delivered（回复“尚未签收”，不得编造签收日期）；不存在返回 not_found（回复“订单不存在”）；工具报错/超时返回 unknown（回复“暂时无法核实”）。\n"
    "4. 最终只输出合法 JSON 对象，不要附加 markdown 代码块：\n"
    '{"outcome": "eligible|ineligible|need_order_id|not_found|not_delivered|unknown", "answer": "给用户的中文解释，含订单号、签收天数与依据规则原文"}'
)

TOOLS = [
    {
        "type": "function",
        "name": "lookup_order",
        "description": "按订单号查询订单状态与签收日期。",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "订单号，例如 A100、B200"},
            },
            "required": ["order_id"],
        },
    },
    {
        "type": "function",
        "name": "search_policy",
        "description": "根据订单签收日期（YYYY-MM-DD）查询适用的售后退货规则编号与原文。",
        "parameters": {
            "type": "object",
            "properties": {
                "signed_on": {"type": "string", "description": "签收日期，格式 YYYY-MM-DD"},
            },
            "required": ["signed_on"],
        },
    },
]


def _dispatch_tool(tool_name: str) -> Callable[..., dict[str, Any]] | None:
    """根据模型请求的工具名，返回本地对应的只读 Python 函数。"""
    # TODO 2：把字典里的 "___TODO_2A___" 和 "___TODO_2B___" 改成真正的工具名 "lookup_order" 和 "search_policy"
    registry: dict[str, Callable[..., dict[str, Any]]] = {
        "lookup_order": lookup_order,
        "search_policy": search_policy,
    }
    return registry.get(tool_name)


def _format_input(message: str, history: list[dict[str, Any]]) -> str:
    """把当前会话历史整理成简洁文本上下文（不包含任何预期真值）。"""
    if not history:
        return message
    lines = ["以下是同一会话的历史对话（按时间顺序）："]
    for idx, item in enumerate(history[-6:], start=1):
        lines.append(f"第{idx}轮 用户：{item.get('message', '')}")
        lines.append(f"第{idx}轮 助手：{item.get('answer', '')}")
    lines.append(f"当前轮 用户：{message}")
    return "\n".join(lines)


def _parse_model_json(text: str) -> tuple[str, str]:
    """安全解析模型最终返回的 JSON；解析失败时降级为 unknown，避免猜结论。"""
    cleaned = text.strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        data = json.loads(candidate)
        outcome = str(data.get("outcome", "unknown")).strip()
        answer = str(data.get("answer", "")).strip()
        if outcome in ALLOWED_OUTCOMES and answer:
            return outcome, answer
    except Exception:
        pass
    return "unknown", f"暂时无法核实：模型输出未按约定格式返回（原始片段：{cleaned[:120]}）。"


def run_online_agent(
    session_id: str,
    message: str,
    history: list[dict[str, Any]] | None = None,
    system_instruction: str | None = None,
    prompt_version: str | None = None,
) -> dict[str, Any]:
    """调用真实 Gemini 模型完成带工具调用与 trace 记录的一轮售后查询。"""
    _ = session_id
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("未配置 GEMINI_API_KEY：请先在本地 .env 文件中填入你的密钥。")

    model_id = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if "___TODO_" in model_id:
        raise ValueError("请先完成 app/online_agent.py 的 TODO 1（设置 DEFAULT_MODEL 或 .env 中的 GEMINI_MODEL）。")

    if _dispatch_tool("lookup_order") is None or _dispatch_tool("search_policy") is None:
        raise ValueError("请先完成 app/online_agent.py 的 TODO 2（注册 lookup_order 和 search_policy 工具）。")

    from google import genai

    client = genai.Client(api_key=api_key, http_options={"timeout": 120_000})
    sys_prompt = system_instruction or PROMPT_A
    active_prompt_version = prompt_version or os.getenv("PROMPT_VERSION", "v1")
    trace: list[dict[str, Any]] = []

    interaction = client.interactions.create(
        model=model_id,
        system_instruction=sys_prompt,
        input=_format_input(message, history or []),
        tools=TOOLS,
    )

    turn_counter = 0
    for _round in range(MAX_TOOL_ROUNDS):
        function_calls = [
            step for step in (interaction.steps or []) if getattr(step, "type", None) == "function_call"
        ]
        if not function_calls:
            break

        tool_results: list[dict[str, Any]] = []
        for fc in function_calls:
            turn_counter += 1
            fn_name = str(fc.name)
            fn_args = dict(fc.arguments or {})
            func = _dispatch_tool(fn_name)
            if func is None:
                result_payload: dict[str, Any] = {"error": f"unknown tool: {fn_name}"}
                trace.append(
                    {
                        "turn": turn_counter,
                        "tool_name": fn_name,
                        "args": fn_args,
                        "summary": f"tool_error: unknown tool {fn_name}",
                        "status": "tool_error",
                        "latency_ms": 0.0,
                    }
                )
            else:
                try:
                    result_payload = _execute_tool(
                        trace=trace,
                        turn=turn_counter,
                        tool_name=fn_name,
                        args=fn_args,
                        func=func,
                    )
                except Exception as exc:
                    result_payload = {"error": f"tool_error: {exc}"}

            # TODO 3：把 "___TODO_3___" 改成 Interactions API 要求的工具结果 step 类型："function_result"
            result_step_type = "function_result"
            if "___TODO_" in result_step_type:
                raise ValueError("请先完成 app/online_agent.py 的 TODO 3（填写 function_result）。")

            tool_results.append(
                {
                    "type": result_step_type,
                    "name": fn_name,
                    "call_id": fc.id,
                    "result": [{"type": "text", "text": json.dumps(result_payload, ensure_ascii=False)}],
                }
            )

        interaction = client.interactions.create(
            model=model_id,
            previous_interaction_id=interaction.id,
            system_instruction=sys_prompt,
            tools=TOOLS,
            input=tool_results,
        )

    final_text = interaction.output_text or ""
    outcome, answer = _parse_model_json(final_text)

    return {
        "answer": answer,
        "outcome": outcome,
        "trace": trace,
        "mode": "online",
        "dataset_version": DATASET_VERSION,
        "model_id": model_id,
        "prompt_version": active_prompt_version,
    }
