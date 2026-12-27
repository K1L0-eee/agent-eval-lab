"""基于标准库 sqlite3 的运行记录持久化。"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_db_path() -> Path:
    """解析数据库文件路径，相对路径固定落在 agent-eval-lab 根目录下。"""
    raw = os.getenv("DB_PATH", "agent_eval.db").strip() or "agent_eval.db"
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _connect() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """初始化 runs 表。"""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                message TEXT NOT NULL,
                answer TEXT NOT NULL,
                outcome TEXT NOT NULL,
                trace_json TEXT NOT NULL,
                mode TEXT NOT NULL,
                dataset_version TEXT NOT NULL,
                model_id TEXT NOT NULL,
                prompt_version TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_run(record: dict[str, Any]) -> None:
    """保存单次运行记录。"""
    init_db()
    created_at = record.get("created_at") or datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO runs (
                run_id, session_id, message, answer, outcome, trace_json,
                mode, dataset_version, model_id, prompt_version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["run_id"],
                record["session_id"],
                record["message"],
                record["answer"],
                record["outcome"],
                json.dumps(record["trace"], ensure_ascii=False),
                record["mode"],
                record["dataset_version"],
                record["model_id"],
                record["prompt_version"],
                created_at,
            ),
        )
        conn.commit()


def get_run(run_id: str) -> dict[str, Any] | None:
    """按 run_id 读取单次运行记录；不存在返回 None。"""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "run_id": row["run_id"],
        "session_id": row["session_id"],
        "message": row["message"],
        "answer": row["answer"],
        "outcome": row["outcome"],
        "trace": json.loads(row["trace_json"]),
        "mode": row["mode"],
        "dataset_version": row["dataset_version"],
        "model_id": row["model_id"],
        "prompt_version": row["prompt_version"],
        "created_at": row["created_at"],
    }


def list_session_runs(session_id: str) -> list[dict[str, Any]]:
    """按写入顺序读取某个会话的全部历史记录，严格按 session_id 隔离。"""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM runs WHERE session_id = ? ORDER BY rowid ASC",
            (session_id,),
        ).fetchall()
    return [
        {
            "run_id": row["run_id"],
            "session_id": row["session_id"],
            "message": row["message"],
            "answer": row["answer"],
            "outcome": row["outcome"],
            "trace": json.loads(row["trace_json"]),
            "mode": row["mode"],
            "dataset_version": row["dataset_version"],
            "model_id": row["model_id"],
            "prompt_version": row["prompt_version"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]
