import json
import logging
from datetime import datetime, timezone, timedelta

from openai import AsyncOpenAI

from src.models import Message, AnalysisResult, LearnResult, LLMConfig

logger = logging.getLogger(__name__)

LOCAL_TZ = timezone(timedelta(hours=8))

SYSTEM_PROMPT = """你是一个专业的对话分析助手。分析以下 QQ 聊天记录，输出 JSON 格式的分析结果。

输出必须严格遵循以下 JSON 结构：
{
  "topic_summary": "1-2句话的当前话题摘要",
  "sentiment": "各参与者的情绪描述，注明情绪变化",
  "knowledge_cards": ["提取的知识点，包括：事实、观点、链接、决策、待办事项"],
  "key_quotes": ["值得保留的原话摘录，标注发言人"]
}

所有提及群友名称时必须使用 @昵称 格式（例如：@张三 认为...）。
每条知识卡要具体、有信息量。关键引用要保留原始表达和发言人。"""

LEARN_PROMPT = """你是一个技术学习助手。分析以下 QQ 技术群聊记录，提炼其中有价值的技术知识点。

输出必须严格遵循以下 JSON 结构：
{
  "topic": "当前技术讨论主题（1-2句话）",
  "concepts": ["提取的技术概念、原理、方法论"],
  "code_snippets": ["讨论中出现的代码示例或命令行用法"],
  "tools": ["提及的工具、库、框架、资源"],
  "insights": ["有价值的观点、经验总结、踩坑记录"],
  "references": ["值得保留的原话摘录，标注发言人"]
}

所有提及群友名称时必须使用 @昵称 格式。
输出要面向学习：概念要准确，代码要完整可用，工具要注明用途。"""


def _format_time(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=LOCAL_TZ).strftime("%H:%M:%S")


def build_analysis_prompt(messages: list[Message], context: list[Message] | None = None) -> str:
    lines = []
    if context:
        lines.append("=== 上文回顾 ===")
        for msg in context[-30:]:
            time_str = _format_time(msg.time)
            lines.append(f"[{time_str}] {msg.nickname}: {msg.text}")
        lines.append("=== 当前消息 ===")
    for msg in messages:
        time_str = _format_time(msg.time)
        lines.append(f"[{time_str}] {msg.nickname}: {msg.text}")
    return "\n".join(lines)


class Analyzer:
    def __init__(self, config: LLMConfig):
        self._config = config
        self._client = AsyncOpenAI(
            base_url=config.base_url,
            api_key=config.api_key,
        )
        self._consecutive_failures = 0

    async def analyze(
        self, messages: list[Message], chat_name: str = "", context: list[Message] | None = None
    ) -> AnalysisResult | None:
        user_prompt = build_analysis_prompt(messages, context)
        base = messages[0]

        try:
            response = await self._client.chat.completions.create(
                model=self._config.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self._config.temperature,
                max_tokens=self._config.max_tokens,
                timeout=120,
            )
        except Exception as e:
            self._consecutive_failures += 1
            logger.error(f"LLM API call failed (x{self._consecutive_failures}): {e}")
            if self._consecutive_failures >= 3:
                logger.critical("连续 3 次 LLM 调用失败，请检查 API 配置")
            return None

        self._consecutive_failures = 0
        raw = response.choices[0].message.content

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning(f"LLM returned non-JSON: {raw[:200]}")
            return AnalysisResult(
                chat_type=base.chat_type,
                chat_id=base.chat_id,
                chat_name=chat_name,
                topic_summary="(解析失败)",
                sentiment="",
                knowledge_cards=[],
                key_quotes=[],
                raw_output=raw,
            )

        return AnalysisResult(
            chat_type=base.chat_type,
            chat_id=base.chat_id,
            chat_name=chat_name,
            topic_summary=data.get("topic_summary", ""),
            sentiment=data.get("sentiment", ""),
            knowledge_cards=data.get("knowledge_cards", []),
            key_quotes=data.get("key_quotes", []),
            raw_output=raw,
        )

    async def analyze_learn(
        self, messages: list[Message], chat_name: str = "", context: list[Message] | None = None, prev_learn: LearnResult | None = None
    ) -> LearnResult | None:
        user_prompt = build_analysis_prompt(messages, context)
        if prev_learn:
            prev_text = json.dumps({
                "topic": prev_learn.topic,
                "concepts": prev_learn.concepts,
                "tools": prev_learn.tools,
                "insights": prev_learn.insights,
            }, ensure_ascii=False)
            user_prompt = f"=== 上次学习记录 ===\n{prev_text}\n\n" + user_prompt
        base = messages[0] if messages else None

        try:
            response = await self._client.chat.completions.create(
                model=self._config.model,
                messages=[
                    {"role": "system", "content": LEARN_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self._config.temperature,
                max_tokens=self._config.max_tokens,
                timeout=120,
            )
        except Exception as e:
            self._consecutive_failures += 1
            logger.error(f"LLM learn API call failed (x{self._consecutive_failures}): {e}")
            return None

        self._consecutive_failures = 0
        raw = response.choices[0].message.content

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning(f"Learn: LLM returned non-JSON")
            if base:
                return LearnResult(chat_type=base.chat_type, chat_id=base.chat_id, chat_name=chat_name, topic=raw)
            return None

        return LearnResult(
            chat_type=base.chat_type if base else "group",
            chat_id=base.chat_id if base else "",
            chat_name=chat_name,
            topic=data.get("topic", ""),
            concepts=data.get("concepts", []),
            code_snippets=data.get("code_snippets", []),
            tools=data.get("tools", []),
            insights=data.get("insights", []),
            references=data.get("references", []),
        )
