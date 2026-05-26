import asyncio
import json
import logging

import websockets
from websockets.asyncio.client import ClientConnection

from src.models import Message
from src.buffer import MessageBuffer

logger = logging.getLogger(__name__)


def _extract_text(message_data) -> str:
    if isinstance(message_data, str):
        return message_data
    if isinstance(message_data, list):
        parts = []
        for segment in message_data:
            if isinstance(segment, dict) and segment.get("type") == "text":
                parts.append(segment.get("data", {}).get("text", ""))
        return "".join(parts)
    return str(message_data)


def _parse_onebot_message(raw: dict) -> Message | None:
    post_type = raw.get("post_type")
    if post_type != "message":
        return None

    msg_type = raw.get("message_type")
    if msg_type not in ("private", "group"):
        return None

    text = _extract_text(raw.get("message", ""))
    if not text.strip():
        return None

    sender = raw.get("sender", {})

    if msg_type == "private":
        chat_id = str(raw.get("user_id", ""))
        chat_type = "private"
    else:
        chat_id = str(raw.get("group_id", ""))
        chat_type = "group"

    return Message(
        message_id=str(raw.get("message_id", "")),
        user_id=str(raw.get("user_id", "")),
        nickname=sender.get("nickname", sender.get("card", "unknown")),
        chat_type=chat_type,
        chat_id=chat_id,
        text=text,
        time=raw.get("time", 0),
    )


from src.store import MessageStore
from src.name_resolver import NameResolver


async def connect_ws(url: str, access_token: str, buffer: MessageBuffer, whitelist: list[str], store: MessageStore | None = None, name_resolver: NameResolver | None = None):
    if access_token:
        url = url + ("&" if "?" in url else "?") + f"access_token={access_token}"
    logger.info(f"Chat whitelist: {whitelist if whitelist else '(all)'}")
    backoff = 1
    while True:
        try:
            async with websockets.connect(url, open_timeout=10) as ws:
                logger.info(f"Connected to {url}")
                backoff = 1
                async for raw_msg in ws:
                    try:
                        data = json.loads(raw_msg)
                        msg = _parse_onebot_message(data)
                        if msg:
                            if whitelist and msg.chat_id not in whitelist:
                                continue
                            buffer.add(msg)
                            if store:
                                store.insert(msg)
                            if name_resolver and msg.chat_type == "group":
                                asyncio.create_task(name_resolver.get_group_name(msg.chat_id))
                    except json.JSONDecodeError:
                        logger.debug(f"Skipped non-JSON message: {raw_msg[:100]}")
                    except Exception:
                        logger.exception("Error processing message")
        except (websockets.ConnectionClosed, OSError) as e:
            logger.warning(f"Disconnected: {e}. Reconnecting in {backoff}s...")
            await asyncio.sleep(backoff)
            backoff = min(60, backoff * 2)
