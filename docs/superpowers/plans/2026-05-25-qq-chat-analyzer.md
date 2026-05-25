# QQ 实时对话 AI 分析系统 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个 Python asyncio 程序，通过 WebSocket 接收 NapCatQQ 推送的 QQ 消息，每 2 分钟批量送入 DeepSeek API 做对话分析，结果终端输出并落盘。

**Architecture:** 单进程 asyncio 事件循环，WebSocket → Buffer → Analyzer → Output 四层管道。各层通过 asyncio.Queue 解耦。

**Tech Stack:** Python 3.11+, websockets, httpx, openai SDK, rich, PyYAML

---

### Task 1: 项目骨架与依赖

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `src/__init__.py`
- Create: `config.example.yaml`

- [ ] **Step 1: 创建 requirements.txt**

```txt
websockets>=13.0
httpx>=0.28.0
openai>=1.60.0
rich>=13.9.0
PyYAML>=6.0
```

- [ ] **Step 2: 创建 .gitignore**

```
__pycache__/
*.pyc
.env
data/
config.yaml
```

- [ ] **Step 3: 创建 src/__init__.py**（空文件）

```bash
touch src/__init__.py
```

- [ ] **Step 4: 创建 config.example.yaml**

```yaml
ws:
  url: "ws://localhost:3001"

buffer:
  flush_interval: 120

llm:
  provider: "openai_compatible"
  base_url: "https://api.deepseek.com"
  api_key: "${DEEPSEEK_API_KEY}"
  model: "deepseek-chat"
  max_tokens: 2048
  temperature: 0.3

output:
  data_dir: "data"
```

- [ ] **Step 5: 安装依赖**

```bash
pip install -r requirements.txt
```

- [ ] **Step 6: Commit**

```bash
git add requirements.txt .gitignore src/__init__.py config.example.yaml
git commit -m "chore: project skeleton with dependencies and config template"
```

---

### Task 2: 配置加载器

**Files:**
- Create: `src/config.py`
- Create: `src/models.py`

- [ ] **Step 1: 创建 models.py 定义数据类型**

```python
from dataclasses import dataclass, field


@dataclass
class Message:
    message_id: str
    user_id: str
    nickname: str
    chat_type: str  # "private" or "group"
    chat_id: str    # user_id for private, group_id for group
    text: str
    time: int       # unix timestamp in seconds


@dataclass
class AnalysisResult:
    chat_type: str
    chat_id: str
    chat_name: str
    topic_summary: str
    sentiment: str
    knowledge_cards: list[str] = field(default_factory=list)
    key_quotes: list[str] = field(default_factory=list)
    raw_output: str = ""


@dataclass
class WSConfig:
    url: str = "ws://localhost:3001"


@dataclass
class BufferConfig:
    flush_interval: int = 120


@dataclass
class LLMConfig:
    provider: str = "openai_compatible"
    base_url: str = "https://api.deepseek.com"
    api_key: str = ""
    model: str = "deepseek-chat"
    max_tokens: int = 2048
    temperature: float = 0.3


@dataclass
class OutputConfig:
    data_dir: str = "data"


@dataclass
class AppConfig:
    ws: WSConfig = field(default_factory=WSConfig)
    buffer: BufferConfig = field(default_factory=BufferConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
```

- [ ] **Step 2: 编写 config.py 测试（先写测试）**

```python
import os
import tempfile
import pytest
from src.config import load_config


def test_load_config_with_env_var_expansion():
    yaml_content = """
ws:
  url: "ws://localhost:9999"
buffer:
  flush_interval: 60
llm:
  provider: "openai_compatible"
  base_url: "https://api.deepseek.com"
  api_key: "${TEST_API_KEY}"
  model: "deepseek-chat"
  max_tokens: 2048
  temperature: 0.3
output:
  data_dir: "data"
"""
    os.environ["TEST_API_KEY"] = "sk-test-123"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        tmp_path = f.name

    try:
        config = load_config(tmp_path)
        assert config.ws.url == "ws://localhost:9999"
        assert config.buffer.flush_interval == 60
        assert config.llm.api_key == "sk-test-123"
        assert config.llm.model == "deepseek-chat"
    finally:
        os.unlink(tmp_path)
        del os.environ["TEST_API_KEY"]


def test_load_config_defaults():
    yaml_content = """
ws:
  url: "ws://localhost:4000"
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        tmp_path = f.name

    try:
        config = load_config(tmp_path)
        assert config.buffer.flush_interval == 120
        assert config.llm.model == "deepseek-chat"
    finally:
        os.unlink(tmp_path)


def test_load_config_missing_file():
    with pytest.raises(SystemExit):
        load_config("/nonexistent/config.yaml")
```

- [ ] **Step 3: 编写 config.py**

```python
import os
import re
import sys
from pathlib import Path

import yaml

from src.models import AppConfig, WSConfig, BufferConfig, LLMConfig, OutputConfig

_ENV_VAR_RE = re.compile(r"\$\{(\w+)\}")


def _expand_env(value):
    if isinstance(value, str):
        match = _ENV_VAR_RE.fullmatch(value)
        if match:
            return os.environ.get(match.group(1), "")
        return _ENV_VAR_RE.sub(
            lambda m: os.environ.get(m.group(1), m.group(0)), value
        )
    return value


def load_config(path: str = "config.yaml") -> AppConfig:
    p = Path(path)
    if not p.exists():
        print(f"Config file not found: {p.absolute()}")
        sys.exit(1)

    with open(p) as f:
        raw = yaml.safe_load(f) or {}

    ws_raw = raw.get("ws", {})
    buffer_raw = raw.get("buffer", {})
    llm_raw = raw.get("llm", {})
    output_raw = raw.get("output", {})

    ws = WSConfig(url=ws_raw.get("url", "ws://localhost:3001"))
    buffer = BufferConfig(flush_interval=buffer_raw.get("flush_interval", 120))
    llm = LLMConfig(
        provider=llm_raw.get("provider", "openai_compatible"),
        base_url=llm_raw.get("base_url", "https://api.deepseek.com"),
        api_key=_expand_env(llm_raw.get("api_key", "")),
        model=llm_raw.get("model", "deepseek-chat"),
        max_tokens=llm_raw.get("max_tokens", 2048),
        temperature=float(llm_raw.get("temperature", 0.3)),
    )
    output = OutputConfig(data_dir=output_raw.get("data_dir", "data"))

    return AppConfig(ws=ws, buffer=buffer, llm=llm, output=output)
```

- [ ] **Step 4: 运行测试验证**

```bash
pip install pytest && python -m pytest tests/test_config.py -v
```
Expected: 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add src/models.py src/config.py tests/test_config.py
git commit -m "feat: add config loader with env var expansion"
```

---

### Task 3: 消息缓冲器

**Files:**
- Create: `src/buffer.py`
- Test: `tests/test_buffer.py`

- [ ] **Step 1: 编写 buffer 测试**

```python
import asyncio
import pytest
from src.buffer import MessageBuffer
from src.models import Message


def make_msg(chat_type="group", chat_id="111", user_id="123", text="hello"):
    return Message(
        message_id="1",
        user_id=user_id,
        nickname="TestUser",
        chat_type=chat_type,
        chat_id=chat_id,
        text=text,
        time=1000,
    )


@pytest.mark.asyncio
async def test_add_and_flush():
    buffer = MessageBuffer()
    msg1 = make_msg(text="hello")
    msg2 = make_msg(text="world")

    buffer.add(msg1)
    buffer.add(msg2)

    flushed = await buffer.flush()

    assert ("group", "111") in flushed
    assert len(flushed[("group", "111")]) == 2
    assert flushed[("group", "111")][0].text == "hello"
    assert flushed[("group", "111")][1].text == "world"


@pytest.mark.asyncio
async def test_multiple_chats():
    buffer = MessageBuffer()
    buffer.add(make_msg(chat_type="group", chat_id="111", text="g1"))
    buffer.add(make_msg(chat_type="private", chat_id="222", text="p1"))
    buffer.add(make_msg(chat_type="group", chat_id="111", text="g2"))

    flushed = await buffer.flush()

    assert len(flushed) == 2
    assert len(flushed[("group", "111")]) == 2
    assert len(flushed[("private", "222")]) == 1


@pytest.mark.asyncio
async def test_flush_clears_buffer():
    buffer = MessageBuffer()
    buffer.add(make_msg())

    await buffer.flush()
    flushed_again = await buffer.flush()

    assert len(flushed_again) == 0


@pytest.mark.asyncio
async def test_buffer_initial_state():
    buffer = MessageBuffer()
    flushed = await buffer.flush()
    assert flushed == {}
```

- [ ] **Step 2: 编写 buffer.py**

```python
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
        self._buffers.clear()
        self._buffers.default_factory = list
        return result
```

- [ ] **Step 3: 运行测试**

```bash
python -m pytest tests/test_buffer.py -v
```
Expected: 4 tests PASS

- [ ] **Step 4: Commit**

```bash
git add src/buffer.py tests/test_buffer.py
git commit -m "feat: add message buffer with per-chat grouping"
```

---

### Task 4: LLM 分析引擎

**Files:**
- Create: `src/analyzer.py`
- Test: `tests/test_analyzer.py`

- [ ] **Step 1: 编写 analyzer 测试（mock API 调用）**

```python
import json
import pytest
from unittest.mock import AsyncMock, patch
from src.analyzer import Analyzer, build_analysis_prompt
from src.models import Message, AnalysisResult, LLMConfig


def make_msg(chat_type="group", chat_id="111", user_id="123", nickname="Alice", text="hello"):
    return Message(
        message_id="1", user_id=user_id, nickname=nickname,
        chat_type=chat_type, chat_id=chat_id,
        text=text, time=1000,
    )


def test_build_analysis_prompt():
    messages = [
        make_msg(nickname="Alice", text="今天天气真好"),
        make_msg(nickname="Bob", text="是啊，适合出去玩"),
    ]
    prompt = build_analysis_prompt(messages)
    assert "Alice" in prompt
    assert "Bob" in prompt
    assert "今天天气真好" in prompt
    assert "是啊，适合出去玩" in prompt


@pytest.mark.asyncio
async def test_analyze_success():
    config = LLMConfig(api_key="sk-test", model="deepseek-chat")
    analyzer = Analyzer(config)

    mock_response = {
        "choices": [{
            "message": {
                "content": json.dumps({
                    "topic_summary": "Alice 和 Bob 在讨论天气",
                    "sentiment": "两人情绪积极愉快",
                    "knowledge_cards": ["今天天气好"],
                    "key_quotes": ["今天天气真好 —Alice"]
                })
            }
        }]
    }

    with patch.object(analyzer._client.chat.completions, "create", AsyncMock(return_value=mock_response)):
        messages = [
            make_msg(nickname="Alice", text="今天天气真好"),
        ]
        result = await analyzer.analyze(messages, chat_name="测试群")

        assert result.chat_type == "group"
        assert result.chat_id == "111"
        assert result.chat_name == "测试群"
        assert "天气" in result.topic_summary
        assert result.sentiment
        assert len(result.knowledge_cards) > 0
        assert len(result.key_quotes) > 0
```

- [ ] **Step 2: 编写 analyzer.py**

```python
import json
import logging
from datetime import datetime, timezone, timedelta

from openai import AsyncOpenAI

from src.models import Message, AnalysisResult, LLMConfig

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

每条知识卡要具体、有信息量。关键引用要保留原始表达和发言人。"""


def _format_time(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=LOCAL_TZ).strftime("%H:%M:%S")


def build_analysis_prompt(messages: list[Message]) -> str:
    lines = []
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
        self, messages: list[Message], chat_name: str = ""
    ) -> AnalysisResult | None:
        user_prompt = build_analysis_prompt(messages)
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
                timeout=30,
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
```

- [ ] **Step 3: 运行测试**

```bash
python -m pytest tests/test_analyzer.py -v
```
Expected: 2 tests PASS

- [ ] **Step 4: Commit**

```bash
git add src/analyzer.py tests/test_analyzer.py
git commit -m "feat: add LLM analyzer with structured prompt and retry logic"
```

---

### Task 5: 输出模块

**Files:**
- Create: `src/output.py`
- Test: `tests/test_output.py`

- [ ] **Step 1: 编写 output 测试**

```python
import json
import os
import tempfile
from datetime import datetime, timezone, timedelta

import pytest
from src.output import OutputWriter, format_console
from src.models import AnalysisResult


LOCAL_TZ = timezone(timedelta(hours=8))


def test_format_console():
    result = AnalysisResult(
        chat_type="group",
        chat_id="111",
        chat_name="测试群",
        topic_summary="讨论天气",
        sentiment="积极",
        knowledge_cards=["今天天气好"],
        key_quotes=["今天天气真好 —Alice"],
    )
    output = format_console(result)
    assert "测试群" in output
    assert "讨论天气" in output
    assert "积极" in output
    assert "今天天气好" in output


def test_write_files():
    result = AnalysisResult(
        chat_type="group",
        chat_id="111",
        chat_name="测试群",
        topic_summary="讨论项目进度",
        sentiment="中性",
        knowledge_cards=["待办: 明天提交 PR"],
        key_quotes=["我明天提交 —Bob"],
    )
    messages = [
        {"nickname": "Alice", "text": "进度怎么样？", "time": "12:00:00"},
        {"nickname": "Bob", "text": "我明天提交 PR", "time": "12:01:00"},
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        writer = OutputWriter(data_dir=tmpdir)
        writer.write(result, messages)

        today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
        md_file = os.path.join(tmpdir, today, "111.md")
        jsonl_file = os.path.join(tmpdir, today, "111_raw.jsonl")

        assert os.path.exists(md_file)
        assert os.path.exists(jsonl_file)

        with open(md_file) as f:
            content = f.read()
            assert "讨论项目进度" in content
            assert "明天提交 PR" in content

        with open(jsonl_file) as f:
            lines = f.readlines()
            assert len(lines) == 2


def test_output_directory_auto_created(tmp_path):
    data_dir = tmp_path / "nested" / "data"
    writer = OutputWriter(data_dir=str(data_dir))
    result = AnalysisResult(
        chat_type="private", chat_id="333", chat_name="私聊",
        topic_summary="test", sentiment="", knowledge_cards=[], key_quotes=[],
    )
    writer.write(result, [])
    assert data_dir.exists()
```

- [ ] **Step 2: 编写 output.py**

```python
import json
import logging
import os
from datetime import datetime, timezone, timedelta

from src.models import AnalysisResult

logger = logging.getLogger(__name__)

LOCAL_TZ = timezone(timedelta(hours=8))


def format_console(result: AnalysisResult) -> str:
    from rich.console import Console
    from rich.panel import Panel
    from rich.text import Text
    from rich import box

    console = Console(force_terminal=True, width=120)

    header_text = Text()
    header_text.append(f"{result.chat_name or result.chat_id}", style="bold cyan")
    header_text.append(f" | {result.chat_type}", style="dim")
    header_text.append(f" | {datetime.now(LOCAL_TZ).strftime('%Y-%m-%d %H:%M:%S')}", style="dim")

    panel = Panel(
        header_text,
        box=box.HEAVY,
        border_style="cyan",
        padding=(0, 2),
    )

    parts = [str(panel)]

    body_lines = []
    body_lines.append(f"[bold]📝 话题摘要:[/bold] {result.topic_summary}")
    if result.sentiment:
        body_lines.append(f"[bold]💭 情绪:[/bold] {result.sentiment}")
    if result.knowledge_cards:
        body_lines.append("[bold]📚 知识卡:[/bold]")
        for card in result.knowledge_cards:
            body_lines.append(f"  • {card}")
    if result.key_quotes:
        body_lines.append("[bold]💬 关键引用:[/bold]")
        for quote in result.key_quotes:
            body_lines.append(f"  > {quote}")

    parts.append("\n".join(body_lines))
    parts.append("─" * 80)
    return "\n".join(parts)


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
            if result.knowledge_cards:
                f.write("**知识卡:**\n")
                for card in result.knowledge_cards:
                    f.write(f"- {card}\n")
                f.write("\n")
            if result.key_quotes:
                f.write("**关键引用:**\n")
                for quote in result.key_quotes:
                    f.write(f"> {quote}\n")
                f.write("\n")
            f.write("---\n")

        with open(jsonl_path, "a") as f:
            for m in messages:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")

        logger.info(f"Wrote analysis to {md_path}")
```

- [ ] **Step 3: 运行测试**

```bash
python -m pytest tests/test_output.py -v
```
Expected: 3 tests PASS

- [ ] **Step 4: Commit**

```bash
git add src/output.py tests/test_output.py
git commit -m "feat: add output writer with rich terminal and file output"
```

---

### Task 6: WebSocket 消息监听器

**Files:**
- Create: `src/ws_listener.py`

这个模块与 NapCatQQ 真实 WebSocket 交互，单元测试价值低，通过集成验证。

- [ ] **Step 1: 编写 ws_listener.py**

```python
import json
import logging
import asyncio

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


async def connect_ws(url: str, buffer: MessageBuffer):
    while True:
        try:
            async with websockets.connect(url) as ws:
                logger.info(f"Connected to {url}")
                async for raw_msg in ws:
                    try:
                        data = json.loads(raw_msg)
                        msg = _parse_onebot_message(data)
                        if msg:
                            buffer.add(msg)
                    except json.JSONDecodeError:
                        logger.debug(f"Skipped non-JSON message: {raw_msg[:100]}")
                    except Exception:
                        logger.exception("Error processing message")
        except (websockets.ConnectionClosed, OSError) as e:
            logger.warning(f"Disconnected: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)
        except Exception as e:
            backoff = min(60, 1)
            logger.error(f"Connection error: {e}. Retrying in {backoff}s...")
            await asyncio.sleep(backoff)
            backoff = min(60, backoff * 2)
```

- [ ] **Step 2: Commit**

```bash
git add src/ws_listener.py
git commit -m "feat: add WebSocket listener with OneBot protocol parsing"
```

---

### Task 7: 主程序入口

**Files:**
- Create: `src/main.py`

- [ ] **Step 1: 编写 main.py**

```python
import asyncio
import logging
import signal
import sys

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

                rich_output = format_console(result)
                print(rich_output)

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

    wss_task = asyncio.create_task(connect_ws(config.ws.url, buffer))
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

    wss_task.cancel()
    flush_task.cancel()
    try:
        await wss_task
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
```

- [ ] **Step 2: Commit**

```bash
git add src/main.py
git commit -m "feat: add main entry point with graceful shutdown"
```

---

### Task 8: 终端入口脚本与 README

**Files:**
- Create: `run.py`（项目根目录入口）
- Create: `README.md`

- [ ] **Step 1: 创建 run.py**

```python
#!/usr/bin/env python3
from src.main import run

if __name__ == "__main__":
    run()
```

- [ ] **Step 2: 创建 README.md**

```markdown
# QQ 实时对话 AI 分析系统

## 前置要求

- Python 3.11+
- [NapCatQQ](https://github.com/NapNeko/NapCatQQ) 已安装并启用正向 WebSocket
- DeepSeek API Key（或其他 OpenAI 兼容 API）

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置
cp config.example.yaml config.yaml
# 编辑 config.yaml，确认 ws.url 指向 NapCatQQ 的 WebSocket 地址
# 设置环境变量: export DEEPSEEK_API_KEY=sk-your-key

# 3. 运行
python run.py
```

## 配置说明

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| ws.url | ws://localhost:3001 | NapCatQQ 正向 WebSocket 地址 |
| buffer.flush_interval | 120 | 分析粒度（秒） |
| llm.model | deepseek-chat | 模型名 |
| llm.api_key | ${DEEPSEEK_API_KEY} | API 密钥，支持环境变量引用 |

## 输出

- 终端：彩色格式化分析结果
- 文件：`data/YYYY-MM-DD/{chat_id}.md`（分析报告）+ `{chat_id}_raw.jsonl`（原始消息）
```

- [ ] **Step 3: Commit**

```bash
git add run.py README.md
git commit -m "docs: add README and entry point script"
```

---

### Task 9: 集成验证

- [ ] **Step 1: 确认所有测试通过**

```bash
python -m pytest tests/ -v
```

- [ ] **Step 2: 确认程序可启动（无 NapCatQQ 时预期 WebSocket 连接失败但不崩溃）**

```bash
timeout 10 python run.py || true
```
Expected: 日志显示尝试连接 WebSocket，连接失败后重试日志，10 秒后 timeout 终止。

- [ ] **Step 3: Commit 最终状态**

```bash
git add .
git commit -m "chore: integration verification complete"
```

---

## 任务依赖图

```
Task 1 (骨架) ──→ Task 2 (配置)
                      │
                      ├──→ Task 3 (缓冲器)
                      ├──→ Task 4 (分析器)
                      │         │
                      └──→ Task 5 (输出) ←──┘
                            │
                            ├──→ Task 6 (WS监听) ──→ Task 7 (主程序) ──→ Task 8 (入口/README)
                            │
                            └───────────────────────────────────────────────→ Task 9 (集成验证)
```

Task 3/4/5 可并行。Task 6 独立。Task 7 依赖 2/3/4/5/6。Task 9 最后。
