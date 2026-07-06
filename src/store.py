import json
import sqlite3
import threading
import time
from pathlib import Path

from src.models import Message, SummaryContext


class MessageStore:
    def __init__(self, db_path: str = "data/messages.db"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_type TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                nickname TEXT NOT NULL,
                text TEXT NOT NULL,
                msg_time INTEGER NOT NULL,
                created_at REAL NOT NULL
            )
        """)
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_chat ON messages(chat_type, chat_id, created_at)")

        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS last_flushed (
                chat_type TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                flushed_at REAL NOT NULL,
                PRIMARY KEY (chat_type, chat_id)
            )
        """)

        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS summary_context (
                chat_type TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                topic_summary TEXT NOT NULL DEFAULT '',
                knowledge TEXT NOT NULL DEFAULT '[]',
                intel TEXT NOT NULL DEFAULT '[]',
                hot_takes TEXT NOT NULL DEFAULT '[]',
                memes TEXT NOT NULL DEFAULT '[]',
                sentiment TEXT NOT NULL DEFAULT '',
                updated_at REAL NOT NULL,
                PRIMARY KEY (chat_type, chat_id)
            )
        """)
        self._conn.commit()

    def insert(self, msg: Message):
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (chat_type, chat_id, user_id, nickname, text, msg_time, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (msg.chat_type, msg.chat_id, msg.user_id, msg.nickname, msg.text, msg.time, time.time()),
            )
            self._conn.commit()

    def get_context(self, chat_type: str, chat_id: str, limit: int = 50, exclude_since: float | None = None) -> list[Message]:
        if exclude_since is not None:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT chat_type, chat_id, user_id, nickname, text, msg_time FROM messages "
                    "WHERE chat_type = ? AND chat_id = ? AND created_at < ? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (chat_type, chat_id, exclude_since, limit),
                ).fetchall()
        else:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT chat_type, chat_id, user_id, nickname, text, msg_time FROM messages "
                    "WHERE chat_type = ? AND chat_id = ? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (chat_type, chat_id, limit),
                ).fetchall()
        rows.reverse()
        return [
            Message(
                message_id="", user_id=r[2], nickname=r[3],
                chat_type=r[0], chat_id=r[1], text=r[4], time=r[5],
            ) for r in rows
        ]

    def mark_flushed(self, chat_type: str, chat_id: str):
        with self._lock:
            self._conn.execute(
                "INSERT INTO last_flushed (chat_type, chat_id, flushed_at) VALUES (?, ?, ?) "
                "ON CONFLICT(chat_type, chat_id) DO UPDATE SET flushed_at = excluded.flushed_at",
                (chat_type, chat_id, time.time()),
            )
            self._conn.commit()

    def get_pending(self, chat_type: str, chat_id: str, limit: int = 2000) -> list[Message]:
        with self._lock:
            row = self._conn.execute(
                "SELECT flushed_at FROM last_flushed WHERE chat_type = ? AND chat_id = ?",
                (chat_type, chat_id),
            ).fetchone()
            since = row[0] if row else 0
            rows = self._conn.execute(
                "SELECT chat_type, chat_id, user_id, nickname, text, msg_time FROM messages "
                "WHERE chat_type = ? AND chat_id = ? AND created_at > ? "
                "ORDER BY created_at ASC LIMIT ?",
                (chat_type, chat_id, since, limit),
            ).fetchall()
        return [
            Message(
                message_id="", user_id=r[2], nickname=r[3],
                chat_type=r[0], chat_id=r[1], text=r[4], time=r[5],
            ) for r in rows
        ]

    def get_pending_chats(self) -> list[tuple[str, str]]:
        with self._lock:
            flushed = {
                (r[0], r[1]): r[2]
                for r in self._conn.execute("SELECT chat_type, chat_id, flushed_at FROM last_flushed").fetchall()
            }
            all_chats = self._conn.execute(
                "SELECT chat_type, chat_id, MAX(created_at) FROM messages GROUP BY chat_type, chat_id"
            ).fetchall()
        return [
            (ct, cid) for ct, cid, latest in all_chats
            if (ct, cid) not in flushed or latest > flushed[(ct, cid)]
        ]

    def get_summary_context(self, chat_type: str, chat_id: str) -> SummaryContext | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT topic_summary, knowledge, intel, hot_takes, memes, sentiment, updated_at "
                "FROM summary_context WHERE chat_type = ? AND chat_id = ?",
                (chat_type, chat_id),
            ).fetchone()
        if not row:
            return None
        return SummaryContext(
            chat_type=chat_type,
            chat_id=chat_id,
            topic_summary=row[0],
            knowledge=json.loads(row[1]),
            intel=json.loads(row[2]),
            hot_takes=json.loads(row[3]),
            memes=json.loads(row[4]),
            sentiment=row[5],
            updated_at=row[6],
        )

    def save_summary_context(self, ctx: SummaryContext):
        with self._lock:
            self._conn.execute(
                "INSERT INTO summary_context (chat_type, chat_id, topic_summary, knowledge, intel, "
                "hot_takes, memes, sentiment, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_type, chat_id) DO UPDATE SET "
                "topic_summary = excluded.topic_summary, knowledge = excluded.knowledge, "
                "intel = excluded.intel, hot_takes = excluded.hot_takes, memes = excluded.memes, "
                "sentiment = excluded.sentiment, updated_at = excluded.updated_at",
                (
                    ctx.chat_type, ctx.chat_id, ctx.topic_summary,
                    json.dumps(ctx.knowledge, ensure_ascii=False),
                    json.dumps(ctx.intel, ensure_ascii=False),
                    json.dumps(ctx.hot_takes, ensure_ascii=False),
                    json.dumps(ctx.memes, ensure_ascii=False),
                    ctx.sentiment, ctx.updated_at,
                ),
            )
            self._conn.commit()

    def trim(self, max_per_chat: int = 2000):
        with self._lock:
            self._conn.execute("""
                DELETE FROM messages WHERE id NOT IN (
                    SELECT id FROM messages
                    GROUP BY chat_type, chat_id
                    ORDER BY created_at DESC
                )
            """)
            self._conn.commit()
