import asyncio
import logging
import signal

from src.config import load_config
from src.buffer import MessageBuffer
from src.analyzer import Analyzer
from src.output import OutputWriter
from src.ws_listener import connect_ws
from src.name_resolver import NameResolver
from src.control_server import ControlServer
from src.store import MessageStore
from src.tg_listener import connect_tg

logger = logging.getLogger(__name__)


async def preload_names(name_resolver: NameResolver, buffer: MessageBuffer):
    seen = set()
    while True:
        await asyncio.sleep(3)
        for chat_id in buffer.status():
            if chat_id not in seen:
                seen.add(chat_id)
                await name_resolver.get_group_name(chat_id)


async def status_logger(buffer: MessageBuffer, name_resolver: NameResolver):
    import time
    now = time.time()
    next_minute = now + (60 - now % 60)
    await asyncio.sleep(next_minute - now)

    last_status = {}
    while True:
        await asyncio.sleep(60)
        status = buffer.status()
        total = sum(status.values())
        diff = total - sum(last_status.values())

        lines = []
        for chat_id, count in status.items():
            prev = last_status.get(chat_id, 0)
            delta = count - prev
            if delta > 0:
                name = name_resolver.resolve("group", chat_id)
                lines.append(f"  [{chat_id}] {name}: +{delta} 条 (共 {count} 条)")

        if lines:
            logger.info(f"消息采集: 最近 1 分钟新增 {diff} 条 | 总计 {total} 条\n" + "\n".join(lines))
        elif total > 0:
            logger.info(f"消息采集: 无新消息 | 总计 {total} 条待分析")

        last_status = dict(status)


async def restore_pending(store: MessageStore, buffer: MessageBuffer):
    pending_chats = store.get_pending_chats()
    restored = 0
    for chat_type, chat_id in pending_chats:
        messages = store.get_pending(chat_type, chat_id)
        for msg in messages:
            buffer.add(msg)
            restored += 1
    if restored > 0:
        logger.info(f"从存储恢复了 {restored} 条待分析消息 ({len(pending_chats)} 个群)")


async def auto_flush_loop(control: ControlServer, config):
    flush_interval = config.buffer.flush_interval
    logger.info(f"自动分析已启动, 间隔={flush_interval}s")
    while True:
        await asyncio.sleep(flush_interval)
        if not control._store:
            continue
        pending = control._store.get_pending_chats()
        if not pending:
            continue
        logger.info(f"自动分析: 处理 {len(pending)} 个有消息的群")
        for chat_type, chat_id in pending:
            try:
                result = await control._do_flush(chat_id)
                if result.get("status") == "ok":
                    logger.info(f"自动分析 [{chat_id}] 完成")
            except Exception:
                logger.exception(f"自动分析 [{chat_id}] 失败")


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

    config = load_config()

    logger.info(f"QQ 聊天分析器启动中, ws={config.ws.url}, model={config.llm.model}")

    buffer = MessageBuffer()
    analyzer_engine = Analyzer(config.llm)
    output_writer = OutputWriter(data_dir=config.output.data_dir)
    name_resolver = NameResolver(config.ws.http_url, config.ws.http_token)
    store = MessageStore()
    await restore_pending(store, buffer)
    control = ControlServer(
        config=config,
        buffer=buffer,
        analyzer=analyzer_engine,
        output_writer=output_writer,
        name_resolver=name_resolver,
        store=store,
    )
    await control.start(port=config.control.port)

    # 自动分析已由 watch 守护进程的阈值触发机制接管
    # auto_flush_task = asyncio.create_task(auto_flush_loop(control, config))


    ws_task = asyncio.create_task(
        connect_ws(config.ws.url, config.ws.access_token, buffer, config.filter.whitelist, store)
    )
    preload_task = asyncio.create_task(preload_names(name_resolver, buffer))
    status_task = asyncio.create_task(status_logger(buffer, name_resolver))

    if config.tg.enabled:
        tg_task = asyncio.create_task(
            connect_tg(config.tg.api_id, config.tg.api_hash, config.tg.phone, buffer, store, name_resolver)
        )
        logger.info(f"Telegram 监听已启用")
    else:
        tg_task = None

    stop_event = asyncio.Event()

    def shutdown():
        logger.info("正在关闭...")
        stop_event.set()

    loop = asyncio.get_event_loop()
    loop.add_signal_handler(signal.SIGINT, shutdown)
    loop.add_signal_handler(signal.SIGTERM, shutdown)

    await stop_event.wait()

    ws_task.cancel()
    # auto_flush_task.cancel()
    preload_task.cancel()
    status_task.cancel()
    if tg_task:
        tg_task.cancel()
    try:
        await ws_task
    except asyncio.CancelledError:
        pass


def run():
    asyncio.run(main())


if __name__ == "__main__":
    run()
