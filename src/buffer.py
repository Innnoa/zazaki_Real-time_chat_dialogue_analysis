from collections import defaultdict

from src.models import Message


class MessageBuffer:
    def __init__(self):
        self._buffers: dict[tuple[str, str], list[Message]] = defaultdict(list)

    def add(self, msg: Message):
        key = (msg.chat_type, msg.chat_id)
        self._buffers[key].append(msg)

    def status(self) -> dict[str, int]:
        return {
            chat_id: len(msgs)
            for (chat_type, chat_id), msgs in self._buffers.items()
        }

    async def flush_one(
        self, chat_type: str, chat_id: str
    ) -> dict[tuple[str, str], list[Message]]:
        key = (chat_type, chat_id)
        if key not in self._buffers:
            return {}
        msgs = self._buffers.pop(key)
        return {key: msgs}

    def put_back(self, chat_type: str, chat_id: str, messages: list[Message]):
        key = (chat_type, chat_id)
        self._buffers[key] = messages + self._buffers.get(key, [])

    async def flush(self) -> dict[tuple[str, str], list[Message]]:
        if not self._buffers:
            return {}
        result = dict(self._buffers)
        self._buffers = defaultdict(list)
        return result
