import sqlite3
import threading
import time
from pathlib import Path

from src.models import Message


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
        self._conn.commit()

    def insert(self, msg: Message):
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (chat_type, chat_id, user_id, nickname, text, msg_time, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (msg.chat_type, msg.chat_id, msg.user_id, msg.nickname, msg.text, msg.time, time.time()),
            )
            self._conn.commit()

    def get_context(self, chat_type: str, chat_id: str, limit: int = 50) -> list[Message]:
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
