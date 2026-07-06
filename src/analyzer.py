import json
import logging
import re
from datetime import datetime, timezone, timedelta

from openai import AsyncOpenAI

from src.models import Message, AnalysisResult, LearnResult, LLMConfig, SummaryContext

logger = logging.getLogger(__name__)

LOCAL_TZ = timezone(timedelta(hours=8))

SYSTEM_PROMPT = """你是一个专业的群聊对话分析助手。分析以下 QQ 聊天记录，输出 JSON 格式的分析结果。

输出必须严格遵循以下 JSON 结构：
{
  "topic_summary": "当前这批消息覆盖的所有讨论话题，1-3句话概括。如果是多话题并行讨论，按时间顺序逐个概括",
  "sentiment": "各参与者的情绪描述，注明情绪变化和转折点。如果有分歧或争论，描述双方立场",
  "knowledge": ["事实性知识：游戏机制、物品来源、公式规则、操作方法、版本机制、数值数据等不随时间和观点变化的内容。每条一句话，写明主题和结论"],
  "intel": ["时效性情报：活动日期、价格档位、绝版/下架提醒、联动预告、更新公告摘要等有时效性的信息。必须包含具体时间或数值"],
  "hot_takes": ["观点槽点：对某事的强烈态度、不满、争议、吐槽、夸赞、评价等主观情绪性表达。必须注明 @发言人 和具体观点"],
  "memes": ["圈内梗：黑话、谐音梗、自嘲、社区文化符号等难以字面理解的表达。附上简短的梗解释"],
  "key_quotes": ["值得保留的原话摘录，每条标注 @发言人"]
}

分类与质量原则：
- 一条信息只归入最匹配的一个类别，不重复出现在多个数组中。
- knowledge 和 intel 的区别：knowledge 是"怎么用/是什么/机制是什么"，intel 是"什么时候/多少钱/会绝版吗"。
- hot_takes 必须有明确的态度或情绪倾向，纯事实不算。同一个人对不同话题的观点要分开记录。
- memes 是圈外人看到字面意思会误解的表达，需要额外解释才理解。如果只是普通网络用语不算梗。
- 如果某条内容不符合以上任何类别，不要强行归类，直接忽略。
- 如果监测到"累计分析摘要"中有已记录的旧知识/情报，不要重复输出，只补充本轮新增的内容。
- 关注信息价值：闲聊、表情包、单纯打招呼、复制粘贴的无关内容不纳入分析。

所有提及群友名称时必须使用 @昵称 格式（例如：@张三 认为...）。
每条条目要具体、有信息量——不要写"讨论了游戏"，要写"讨论了 XX 游戏的 YY 机制，结论是..."。关键引用要保留原始表达和发言人。"""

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

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)\n?```", re.DOTALL)

MAX_BATCH_SIZE = 100


def _extract_json(raw: str) -> str | None:
    m = _CODE_FENCE_RE.search(raw)
    if m:
        return m.group(1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        return raw[start:end + 1]
    return None


def _format_time(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=LOCAL_TZ).strftime("%H:%M:%S")


def _format_context_text(ctx: SummaryContext) -> str:
    parts = []
    if ctx.topic_summary:
        parts.append(f"上轮话题: {ctx.topic_summary}")
    if ctx.sentiment:
        parts.append(f"上轮情绪: {ctx.sentiment}")
    if ctx.knowledge:
        parts.append("上轮知识积累:\n" + "\n".join(f"  - {k}" for k in ctx.knowledge[-10:]))
    if ctx.intel:
        parts.append("上轮情报积累:\n" + "\n".join(f"  - {i}" for i in ctx.intel[-10:]))
    if ctx.hot_takes:
        parts.append("上轮槽点积累:\n" + "\n".join(f"  - {h}" for h in ctx.hot_takes[-10:]))
    if ctx.memes:
        parts.append("上轮梗积累:\n" + "\n".join(f"  - {m}" for m in ctx.memes[-10:]))
    return "\n".join(parts)


def build_analysis_prompt(messages: list[Message], context: list[Message] | None = None, summary_ctx: SummaryContext | None = None) -> str:
    lines = []
    if summary_ctx:
        ctx_text = _format_context_text(summary_ctx)
        if ctx_text:
            lines.append("=== 累计分析摘要（之前分析结果的精华汇总，本轮只补充新增内容，勿重复） ===")
            lines.append(ctx_text)
            lines.append("")
    if context:
        lines.append("=== 上文原始对话回顾（最近 100 条消息，帮助理解对话上下文） ===")
        for msg in context[-100:]:
            time_str = _format_time(msg.time)
            lines.append(f"[{time_str}] {msg.nickname}: {msg.text}")
        lines.append("")
    lines.append("=== 本轮待分析消息（请对以下消息进行分析） ===")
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
        self, messages: list[Message], chat_name: str = "", context: list[Message] | None = None,
        summary_ctx: SummaryContext | None = None,
    ) -> AnalysisResult | None:
        user_prompt = build_analysis_prompt(messages, context, summary_ctx)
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
            logger.error(f"LLM API 调用失败 (第{self._consecutive_failures}次): {e}")
            if self._consecutive_failures >= 3:
                logger.critical("连续 3 次 LLM 调用失败，请检查 API 配置")
            return None

        self._consecutive_failures = 0
        raw = response.choices[0].message.content or ""

        data = None
        for candidate in (raw, _extract_json(raw)):
            if not candidate:
                continue
            try:
                data = json.loads(candidate)
                break
            except json.JSONDecodeError:
                continue

        if data is None:
            logger.warning(f"LLM 返回非 JSON 格式: {raw[:500] or '(空)'}")
            return AnalysisResult(
                chat_type=base.chat_type,
                chat_id=base.chat_id,
                chat_name=chat_name,
                topic_summary="(解析失败: 无法提取 JSON)",
                sentiment="",
                knowledge=[],
                intel=[],
                hot_takes=[],
                memes=[],
                key_quotes=[],
                raw_output=raw,
            )

        return AnalysisResult(
            chat_type=base.chat_type,
            chat_id=base.chat_id,
            chat_name=chat_name,
            topic_summary=data.get("topic_summary", ""),
            sentiment=data.get("sentiment", ""),
            knowledge=data.get("knowledge", []),
            intel=data.get("intel", []),
            hot_takes=data.get("hot_takes", []),
            memes=data.get("memes", []),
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
            logger.error(f"LLM 学习分析 API 调用失败 (第{self._consecutive_failures}次): {e}")
            return None

        self._consecutive_failures = 0
        raw = response.choices[0].message.content

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("学习分析: LLM 返回非 JSON 格式")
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
