import asyncio
import logging

from telethon import TelegramClient, events

from src.models import Message
from src.buffer import MessageBuffer
from src.store import MessageStore
from src.name_resolver import NameResolver

logger = logging.getLogger(__name__)


async def connect_tg(
    api_id: int,
    api_hash: str,
    phone: str,
    buffer: MessageBuffer,
    store: MessageStore | None = None,
    name_resolver: NameResolver | None = None,
):
    client = TelegramClient("data/tg_session", api_id, api_hash)

    @client.on(events.NewMessage(incoming=True))
    async def handler(event):
        try:
            text = event.message.message or ""
            if not text.strip():
                return
            chat = await event.get_chat()
            chat_type = "group" if hasattr(chat, "broadcast") or getattr(chat, "megagroup", False) else "private"
            chat_id = str(chat.id)
            sender = await event.get_sender()
            nickname = getattr(sender, "first_name", "unknown") or "unknown"

            if name_resolver and chat_type == "group":
                title = getattr(chat, "title", "") or chat_id
                name_resolver.set_name(chat_id, title)

            msg = Message(
                message_id=str(event.message.id),
                user_id=str(event.sender_id),
                nickname=nickname,
                chat_type=chat_type,
                chat_id=chat_id,
                text=text,
                time=int(event.message.date.timestamp()),
            )
            buffer.add(msg)
            if store:
                store.insert(msg)
        except Exception:
            logger.debug("Error processing TG message", exc_info=True)

    await client.start(phone=phone)
    logger.info(f"Telegram connected as @{getattr(await client.get_me(), 'username', phone)}")
    await client.run_until_disconnected()
