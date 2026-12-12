from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class AppStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self._lock = threading.RLock()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=20)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def initialize(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS files (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            expected_size INTEGER NOT NULL,
            actual_size INTEGER,
            storage TEXT NOT NULL,
            object_key TEXT NOT NULL,
            purpose TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            uploaded_at TEXT
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            model TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(id),
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            file_ids_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(id),
            model TEXT NOT NULL,
            provider TEXT NOT NULL,
            status TEXT NOT NULL,
            request_json TEXT NOT NULL,
            response_text TEXT NOT NULL DEFAULT '',
            usage_json TEXT NOT NULL DEFAULT '{}',
            error_text TEXT NOT NULL DEFAULT '',
            duration_ms INTEGER,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_messages_conversation
        ON messages(conversation_id, created_at);

        CREATE INDEX IF NOT EXISTS idx_runs_conversation
        ON runs(conversation_id, created_at);
        """
        with self._lock, self._connect() as connection:
            connection.executescript(schema)

    def create_file(
        self,
        *,
        file_id: str,
        owner_id: str,
        filename: str,
        mime_type: str,
        expected_size: int,
        storage: str,
        object_key: str,
        purpose: str,
    ) -> dict[str, Any]:
        created_at = utc_now()
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO files (
                    id, owner_id, filename, mime_type, expected_size,
                    storage, object_key, purpose, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    file_id,
                    owner_id,
                    filename,
                    mime_type,
                    expected_size,
                    storage,
                    object_key,
                    purpose,
                    created_at,
                ),
            )
        return self.get_file(file_id)  # type: ignore[return-value]

    def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT role, content, file_ids_json, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC
                """,
                (conversation_id,),
            ).fetchall()
        return [
            {
                "role": row["role"],
                "content": row["content"],
                "file_ids": json.loads(row["file_ids_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def get_file(self, file_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM files WHERE id = ?", (file_id,)
            ).fetchone()
        return dict(row) if row else None

    def complete_file(self, file_id: str, actual_size: int) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                UPDATE files
                SET status = 'ready', actual_size = ?, uploaded_at = ?
                WHERE id = ?
                """,
                (actual_size, utc_now(), file_id),
            )

    def create_conversation(
        self, *, owner_id: str, category: str, model: str, title: str
    ) -> str:
        conversation_id = new_id("conv")
        now = utc_now()
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversations (
                    id, owner_id, title, category, model, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    owner_id,
                    title[:80] or "新会话",
                    category,
                    model,
                    now,
                    now,
                ),
            )
        return conversation_id

    def conversation_exists(self, conversation_id: str, owner_id: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM conversations
                WHERE id = ? AND owner_id = ?
                """,
                (conversation_id, owner_id),
            ).fetchone()
        return row is not None

    def add_message(
        self,
        *,
        conversation_id: str,
        role: str,
        content: str,
        file_ids: list[str],
    ) -> str:
        message_id = new_id("msg")
        now = utc_now()
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, role, content, file_ids_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    conversation_id,
                    role,
                    content,
                    json.dumps(file_ids, ensure_ascii=False),
                    now,
                ),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
        return message_id

    def create_run(
        self,
        *,
        conversation_id: str,
        model: str,
        provider: str,
        request: dict[str, Any],
    ) -> str:
        run_id = new_id("run")
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO runs (
                    id, conversation_id, model, provider, status,
                    request_json, created_at
                ) VALUES (?, ?, ?, ?, 'running', ?, ?)
                """,
                (
                    run_id,
                    conversation_id,
                    model,
                    provider,
                    json.dumps(request, ensure_ascii=False),
                    utc_now(),
                ),
            )
        return run_id

    def finish_run(
        self,
        *,
        run_id: str,
        status: str,
        response_text: str,
        usage: dict[str, Any],
        duration_ms: int,
        error_text: str = "",
    ) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                UPDATE runs
                SET status = ?, response_text = ?, usage_json = ?,
                    duration_ms = ?, error_text = ?
                WHERE id = ?
                """,
                (
                    status,
                    response_text,
                    json.dumps(usage, ensure_ascii=False),
                    duration_ms,
                    error_text,
                    run_id,
                ),
            )

    def get_run(self, run_id: str, owner_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT r.*
                FROM runs r
                JOIN conversations c ON c.id = r.conversation_id
                WHERE r.id = ? AND c.owner_id = ?
                """,
                (run_id, owner_id),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["request"] = json.loads(result.pop("request_json"))
        result["usage"] = json.loads(result.pop("usage_json"))
        return result

