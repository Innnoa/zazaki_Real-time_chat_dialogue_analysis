import asyncio
import logging

from src.config import load_config
from src.buffer import MessageBuffer
from src.analyzer import Analyzer
from src.output import OutputWriter
from src.ws_listener import connect_ws
from src.tui.app import QQChatAnalyzer

logger = logging.getLogger(__name__)


def run():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    config = load_config()
    buffer = MessageBuffer()
    analyzer_engine = Analyzer(config.llm)
    output_writer = OutputWriter(data_dir=config.output.data_dir)

    app = QQChatAnalyzer(
        config=config,
        buffer=buffer,
        analyzer=analyzer_engine,
        output_writer=output_writer,
    )

    async def _start_ws():
        await connect_ws(
            config.ws.url,
            config.ws.access_token,
            buffer,
            config.filter.whitelist,
        )

    asyncio.get_event_loop().create_task(_start_ws())

    logger.info(
        f"QQ Chat Analyzer TUI starting, ws={config.ws.url}, model={config.llm.model}"
    )
    app.run()


if __name__ == "__main__":
    run()
