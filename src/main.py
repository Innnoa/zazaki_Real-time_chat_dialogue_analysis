import asyncio
import logging
import signal

from src.config import load_config
from src.buffer import MessageBuffer
from src.analyzer import Analyzer
from src.output import OutputWriter, format_console
from src.ws_listener import connect_ws

logger = logging.getLogger(__name__)


async def flush_loop(
    buffer: MessageBuffer,
    analyzer: Analyzer,
    output: OutputWriter,
    interval: int,
):
    while True:
        await asyncio.sleep(interval)
        batches = await buffer.flush()
        if not batches:
            continue

        for (chat_type, chat_id), messages in batches.items():
            chat_name = chat_id
            try:
                result = await analyzer.analyze(messages, chat_name=chat_name)
                if result is None:
                    continue

                text = format_console(result)
                print(text)

                raw_messages = [
                    {
                        "nickname": m.nickname,
                        "text": m.text,
                        "time": m.time,
                    }
                    for m in messages
                ]
                output.write(result, raw_messages)
            except Exception:
                logger.exception(f"Analysis failed for {chat_type}:{chat_id}")


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    config = load_config()

    buffer = MessageBuffer()
    analyzer_engine = Analyzer(config.llm)
    output_writer = OutputWriter(data_dir=config.output.data_dir)

    ws_task = asyncio.create_task(connect_ws(config.ws.url, buffer))
    flush_task = asyncio.create_task(
        flush_loop(buffer, analyzer_engine, output_writer, config.buffer.flush_interval)
    )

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
