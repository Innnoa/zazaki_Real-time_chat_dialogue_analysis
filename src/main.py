import asyncio
import logging
import signal
import time

from src.config import load_config
from src.buffer import MessageBuffer
from src.analyzer import Analyzer
from src.output import OutputWriter, format_console
from src.ws_listener import connect_ws
from src.name_resolver import NameResolver
from src.control_server import ControlServer

logger = logging.getLogger(__name__)


async def flush_loop(
    buffer: MessageBuffer,
    analyzer: Analyzer,
    output: OutputWriter,
    name_resolver: NameResolver,
    control: ControlServer,
    interval: int,
):
    while True:
        await asyncio.sleep(interval)
        batches = await buffer.flush()
        if not batches:
            continue

        for (chat_type, chat_id), messages in batches.items():
            name = name_resolver.resolve(chat_type, chat_id)
            try:
                result = await analyzer.analyze(messages, chat_name=name)
                if result is None:
                    continue

                result.chat_name = name
                text = format_console(result)
                print(text)

                raw_messages = [
                    {"nickname": m.nickname, "text": m.text, "time": m.time}
                    for m in messages
                ]
                output.write(result, raw_messages)
                control.store_result(chat_id, result, time.time())
            except Exception:
                logger.exception(f"Analysis failed for {chat_type}:{chat_id}")


async def preload_names(name_resolver: NameResolver, buffer: MessageBuffer):
    seen = set()
    while True:
        await asyncio.sleep(10)
        for chat_id in buffer.status():
            if chat_id not in seen:
                seen.add(chat_id)
                await name_resolver.get_group_name(chat_id)


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    config = load_config()

    logger.info(f"QQ Chat Analyzer starting, ws={config.ws.url}, model={config.llm.model}")

    buffer = MessageBuffer()
    analyzer_engine = Analyzer(config.llm)
    output_writer = OutputWriter(data_dir=config.output.data_dir)
    name_resolver = NameResolver(config.ws.http_url, config.ws.http_token)
    control = ControlServer(
        config=config,
        buffer=buffer,
        analyzer=analyzer_engine,
        output_writer=output_writer,
        name_resolver=name_resolver,
    )
    await control.start(port=config.control.port)

    ws_task = asyncio.create_task(
        connect_ws(config.ws.url, config.ws.access_token, buffer, config.filter.whitelist)
    )
    flush_task = asyncio.create_task(
        flush_loop(buffer, analyzer_engine, output_writer, name_resolver, control, config.buffer.flush_interval)
    )
    preload_task = asyncio.create_task(preload_names(name_resolver, buffer))

    stop_event = asyncio.Event()

    def shutdown():
        logger.info("Shutting down...")
        stop_event.set()

    loop = asyncio.get_event_loop()
    loop.add_signal_handler(signal.SIGINT, shutdown)
    loop.add_signal_handler(signal.SIGTERM, shutdown)

    await stop_event.wait()

    ws_task.cancel()
    flush_task.cancel()
    preload_task.cancel()
    try:
        await ws_task
    except asyncio.CancelledError:
        pass
    try:
        await flush_task
    except asyncio.CancelledError:
        pass


def run():
    asyncio.run(main())


if __name__ == "__main__":
    run()
