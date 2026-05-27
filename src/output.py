import json
import logging
import os
from datetime import datetime, timezone, timedelta

from src.models import AnalysisResult

logger = logging.getLogger(__name__)

LOCAL_TZ = timezone(timedelta(hours=8))


from src.colorizer import colorize


def format_console(result: AnalysisResult) -> str:
    name = result.chat_name or result.chat_id
    ts = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S")

    lines = []
    lines.append(f"━━━ {name} | {result.chat_type} | {ts} ━━━")
    lines.append(f"话题摘要: {colorize(result.topic_summary)}")
    if result.sentiment:
        lines.append(f"情绪: {colorize(result.sentiment)}")
    if result.knowledge:
        lines.append("知识:")
        for i, card in enumerate(result.knowledge, 1):
            lines.append(f"  {i}. {colorize(card)}")
    if result.intel:
        lines.append("情报:")
        for i, card in enumerate(result.intel, 1):
            lines.append(f"  {i}. {colorize(card)}")
    if result.hot_takes:
        lines.append("槽点:")
        for i, card in enumerate(result.hot_takes, 1):
            lines.append(f"  {i}. {colorize(card)}")
    if result.memes:
        lines.append("梗:")
        for i, card in enumerate(result.memes, 1):
            lines.append(f"  {i}. {colorize(card)}")
    if result.key_quotes:
        lines.append("关键引用:")
        for i, quote in enumerate(result.key_quotes, 1):
            lines.append(f"  {i}. {colorize(quote)}")
    lines.append("─" * 80)
    return "\n".join(lines)


class OutputWriter:
    def __init__(self, data_dir: str):
        self._data_dir = data_dir

    def write(self, result: AnalysisResult, messages: list[dict]):
        today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
        day_dir = os.path.join(self._data_dir, today)
        os.makedirs(day_dir, exist_ok=True)

        md_path = os.path.join(day_dir, f"{result.chat_id}.md")
        jsonl_path = os.path.join(day_dir, f"{result.chat_id}_raw.jsonl")

        ts = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S")

        with open(md_path, "a") as f:
            f.write(f"\n## {ts}\n\n")
            f.write(f"**话题摘要:** {result.topic_summary}\n\n")
            if result.sentiment:
                f.write(f"**情绪:** {result.sentiment}\n\n")
            if result.knowledge:
                f.write("**知识:**\n")
                for card in result.knowledge:
                    f.write(f"- {card}\n")
                f.write("\n")
            if result.intel:
                f.write("**情报:**\n")
                for card in result.intel:
                    f.write(f"- {card}\n")
                f.write("\n")
            if result.hot_takes:
                f.write("**槽点:**\n")
                for card in result.hot_takes:
                    f.write(f"- {card}\n")
                f.write("\n")
            if result.memes:
                f.write("**梗:**\n")
                for card in result.memes:
                    f.write(f"- {card}\n")
                f.write("\n")
            if result.key_quotes:
                f.write("**关键引用:**\n")
                for quote in result.key_quotes:
                    f.write(f"> {quote}\n")
                f.write("\n")
            if result.raw_output and result.topic_summary.startswith("(解析失败"):
                f.write("**原始返回:**\n")
                f.write(f"```\n{result.raw_output}\n```\n\n")
            f.write("---\n")

        with open(jsonl_path, "a") as f:
            for m in messages:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")

        logger.info(f"Wrote analysis to {md_path}")
