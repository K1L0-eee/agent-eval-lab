"""FastAPI 入口：提供 POST /runs 与 GET /runs/{run_id}。"""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from app.agent import run_offline_agent
from app.storage import get_run, init_db, list_session_runs, save_run

# 加载 agent-eval-lab/.env（override=False 确保测试 monkeypatch 和命令行环境变量优先）
load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

OutcomeType = Literal[
    "eligible",
    "ineligible",
    "need_order_id",
    "not_found",
    "not_delivered",
    "unknown",
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="售后查询 Agent 与自动化回归评测台",
    version="0.1.0",
    lifespan=lifespan,
)

STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


@app.get("/", include_in_schema=False)
def index_page() -> FileResponse:
    """返回原生 HTML/JS 轻量对话与 trace 查看页。"""
    return FileResponse(STATIC_INDEX)


class RunCreateRequest(BaseModel):
    session_id: str = Field(..., description="会话标识，用于隔离不同对话")
    message: str = Field(..., description="用户输入消息，不可为空白")

    @field_validator("session_id", "message")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty or whitespace")
        return stripped


class TraceStep(BaseModel):
    turn: int
    tool_name: str
    args: dict[str, Any]
    summary: str
    status: str
    latency_ms: float


class RunResponse(BaseModel):
    run_id: str
    session_id: str
    answer: str
    outcome: OutcomeType
    trace: list[TraceStep]
    mode: str
    dataset_version: str
    model_id: str
    prompt_version: str


@app.post("/runs", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def create_run(payload: RunCreateRequest) -> RunResponse:
    """同步执行一轮售后查询并持久化结果，返回 201。"""
    history = list_session_runs(payload.session_id)
    mode = os.getenv("AGENT_MODE", "offline").strip().lower()
    if mode == "online":
        from app.online_agent import run_online_agent

        result = run_online_agent(
            session_id=payload.session_id,
            message=payload.message,
            history=history,
        )
    else:
        result = run_offline_agent(
            session_id=payload.session_id,
            message=payload.message,
            history=history,
        )
    run_id = uuid4().hex[:12]
    record = {
        "run_id": run_id,
        "session_id": payload.session_id,
        "message": payload.message,
        **result,
    }
    save_run(record)
    return RunResponse(**record)


@app.get("/runs/{run_id}", response_model=RunResponse, status_code=status.HTTP_200_OK)
def read_run(run_id: str) -> RunResponse:
    """按 run_id 查询历史运行记录；不存在返回 404。"""
    record = get_run(run_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"run_id '{run_id}' not found",
        )
    return RunResponse(**record)
