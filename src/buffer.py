from collections import defaultdict

from src.models import Message


class MessageBuffer:
    def __init__(self):
        self._buffers: dict[tuple[str, str], list[Message]] = defaultdict(list)

    def add(self, msg: Message):
        key = (msg.chat_type, msg.chat_id)
        self._buffers[key].append(msg)

    async def flush(self) -> dict[tuple[str, str], list[Message]]:
        if not self._buffers:
            return {}
        result = dict(self._buffers)
        self._buffers = defaultdict(list)
        return result
