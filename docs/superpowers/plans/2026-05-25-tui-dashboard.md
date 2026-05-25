# TUI 看板 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将纯终端输出改为 Textual TUI 看板，支持群聊列表、分析面板、设置弹窗、运行时配置变更。

**Architecture:** Textual App 接管主循环，WebSocket 和 flush timer 作为 background worker + `set_interval`。分析结果通过 `post_message` 推送至 UI 面板。设置弹窗修改配置后可运行时生效或持久化到 config.yaml。

**Tech Stack:** Python 3.11+, Textual >= 0.80.0, 现有组件复用

---

### Task 1: 依赖与目录骨架

**Files:**
- Modify: `requirements.txt`
- Create: `src/tui/__init__.py`
- Create: `src/tui/theme.tcss`

- [ ] **Step 1: 加 textual 依赖**

修改 `requirements.txt`：

```
websockets>=13.0
httpx>=0.28.0
openai>=1.60.0
rich>=13.9.0
PyYAML>=6.0
textual>=0.80.0
```

- [ ] **Step 2: 创建 tui 目录和空 __init__.py**

```bash
mkdir -p src/tui && touch src/tui/__init__.py
```

- [ ] **Step 3: 创建 theme.tcss**

```css
Screen {
    background: #1a1a2e;
}

#header {
    dock: top;
    height: 1;
    background: #16213e;
    color: #e0e0e0;
    padding: 0 1;
}

#header .title {
    color: #00d2ff;
    text-style: bold;
}

#header .keys {
    color: #888;
}

#sidebar {
    width: 28;
    border: solid #2a2a4a;
    background: #16213e;
}

#sidebar ChatEntry {
    height: 3;
    padding: 0 1;
    border-bottom: solid #2a2a4a;
}

#sidebar ChatEntry:hover {
    background: #1f3460;
}

#sidebar ChatEntry.highlight {
    background: #0f3460;
    border-left: solid #00d2ff;
}

#sidebar ChatEntry .chat_name {
    color: #e0e0e0;
    text-style: bold;
}

#sidebar ChatEntry .chat_id {
    color: #888;
    text-style: italic;
}

#sidebar ChatEntry .badge {
    color: #00d2ff;
    text-style: bold;
}

#sidebar .idle {
    color: #666;
}

#sidebar_actions {
    dock: bottom;
    height: 1;
    background: #16213e;
    color: #888;
    padding: 0 1;
}

#analysis {
    padding: 1 2;
    background: #1a1a2e;
}

#analysis .header_line {
    color: #00d2ff;
    text-style: bold;
    padding: 0 0 1 0;
    border-bottom: solid #2a2a4a;
}

#analysis .section_title {
    color: #ffd700;
    text-style: bold;
    margin: 1 0 0 0;
}

#analysis .card_item {
    color: #c0c0c0;
    padding: 0 0 0 2;
}

#analysis .quote_item {
    color: #888;
    padding: 0 0 0 2;
    text-style: italic;
}

#analysis .placeholder {
    color: #555;
    padding: 1 2;
    content-align: center middle;
}

SettingsScreen {
    align: center middle;
    background: #000000 40%;
}

SettingsScreen > Vertical {
    width: 60;
    height: auto;
    background: #16213e;
    border: solid #00d2ff;
    padding: 1 2;
}

SettingsScreen .setting_label {
    color: #00d2ff;
    text-style: bold;
    width: 16;
}

SettingsScreen Input {
    width: 40;
    margin: 0 0 1 0;
}

SettingsScreen #whitelist_view {
    height: 6;
    border: solid #2a2a4a;
    margin: 0 0 1 0;
}

SettingsScreen Button {
    width: 24;
}

SettingsScreen #settings_buttons {
    margin: 1 0 0 0;
    align: center middle;
}
```

- [ ] **Step 4: 安装依赖**

```bash
source venv/bin/activate && pip install textual
```

- [ ] **Step 5: Commit**

```bash
git add requirements.txt src/tui/__init__.py src/tui/theme.tcss
git commit -m "chore: add textual dependency and tui skeleton"
```

---

### Task 2: 消息缓冲状态接口

**Files:**
- Modify: `src/buffer.py`

buffer 需要暴露状态给 sidebar 显示每个群的待处理消息数，以及支持单群强制 flush。

- [ ] **Step 1: 写测试**

```python
import pytest
from src.buffer import MessageBuffer
from src.models import Message


def make_msg(chat_type="group", chat_id="111", text="hello"):
    return Message(
        message_id="1", user_id="123", nickname="A",
        chat_type=chat_type, chat_id=chat_id,
        text=text, time=1000,
    )


@pytest.mark.asyncio
async def test_status_returns_chat_summaries():
    buffer = MessageBuffer()
    buffer.add(make_msg(chat_id="111", text="msg1"))
    buffer.add(make_msg(chat_id="111", text="msg2"))
    buffer.add(make_msg(chat_id="222", text="msg3"))

    status = buffer.status()
    assert len(status) == 2
    assert status["111"] == 2
    assert status["222"] == 1


@pytest.mark.asyncio
async def test_flush_one_returns_single_chat():
    buffer = MessageBuffer()
    buffer.add(make_msg(chat_id="111", text="a"))
    buffer.add(make_msg(chat_id="222", text="b"))

    results = await buffer.flush_one("group", "111")
    assert len(results) == 1
    assert ("group", "111") in results
    assert len(results[("group", "111")]) == 1

    remaining = await buffer.flush()
    assert ("group", "222") in remaining
    assert ("group", "111") not in remaining
```

- [ ] **Step 2: 实现 buffer 新方法**

```python
class MessageBuffer:
    def __init__(self):
        self._buffers: dict[tuple[str, str], list[Message]] = defaultdict(list)

    def add(self, msg: Message):
        key = (msg.chat_type, msg.chat_id)
        self._buffers[key].append(msg)

    def status(self) -> dict[str, int]:
        return {
            chat_id: len(msgs)
            for (chat_type, chat_id), msgs in self._buffers.items()
        }

    async def flush(self) -> dict[tuple[str, str], list[Message]]:
        if not self._buffers:
            return {}
        result = dict(self._buffers)
        self._buffers = defaultdict(list)
        return result

    async def flush_one(
        self, chat_type: str, chat_id: str
    ) -> dict[tuple[str, str], list[Message]]:
        key = (chat_type, chat_id)
        if key not in self._buffers:
            return {}
        msgs = self._buffers.pop(key)
        return {key: msgs}
```

- [ ] **Step 3: 跑测试**

```bash
source venv/bin/activate && python -m pytest tests/test_buffer.py -v
```
Expected: 6 tests PASS (原有 4 个 + 新增 2 个)

- [ ] **Step 4: Commit**

```bash
git add src/buffer.py tests/test_buffer.py
git commit -m "feat: add buffer status() and flush_one() for TUI"
```

---

### Task 3: 配置运行时修改与持久化

**Files:**
- Modify: `src/config.py`

需要 `save_config()` 函数把当前 AppConfig 写回 config.yaml。

- [ ] **Step 1: 写 save_config 测试**

```python
import os
import tempfile
from src.config import load_config, save_config


def test_save_and_reload_config():
    yaml_content = """
ws:
  url: "ws://localhost:9999"
  access_token: "test_token"
filter:
  whitelist: ["111", "222"]
buffer:
  flush_interval: 60
llm:
  model: "test-model"
  base_url: "http://test/api"
  api_key: "sk-test"
  max_tokens: 2048
  temperature: 0.3
output:
  data_dir: "mydata"
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        tmp_path = f.name

    try:
        config = load_config(tmp_path)
        config.buffer.flush_interval = 300
        config.filter.whitelist.append("333")
        save_config(config, tmp_path)

        reloaded = load_config(tmp_path)
        assert reloaded.buffer.flush_interval == 300
        assert "333" in reloaded.filter.whitelist
        assert reloaded.llm.model == "test-model"
    finally:
        os.unlink(tmp_path)
```

- [ ] **Step 2: 实现 save_config**

在 `src/config.py` 末尾追加：

```python
def save_config(config: AppConfig, path: str = "config.yaml"):
    data = {
        "ws": {
            "url": config.ws.url,
            "access_token": config.ws.access_token,
        },
        "buffer": {
            "flush_interval": config.buffer.flush_interval,
        },
        "filter": {
            "whitelist": config.filter.whitelist,
        },
        "llm": {
            "provider": config.llm.provider,
            "base_url": config.llm.base_url,
            "api_key": config.llm.api_key,
            "model": config.llm.model,
            "max_tokens": config.llm.max_tokens,
            "temperature": config.llm.temperature,
        },
        "output": {
            "data_dir": config.output.data_dir,
        },
    }
    with open(path, "w") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
```

- [ ] **Step 3: 跑测试**

```bash
source venv/bin/activate && python -m pytest tests/test_config.py -v
```
Expected: 4 tests PASS

- [ ] **Step 4: Commit**

```bash
git add src/config.py tests/test_config.py
git commit -m "feat: add save_config for runtime config persistence"
```

---

### Task 4: TUI 群聊侧边栏

**Files:**
- Create: `src/tui/sidebar.py`

左侧群聊列表，显示群名/ID + 消息计数，支持选中高亮和底部操作栏。

- [ ] **Step 1: 实现 sidebar.py**

```python
from textual.widgets import Static, ListView, ListItem
from textual.widget import Widget
from textual.containers import Vertical
from textual.reactive import reactive
from textual.message import Message


class ChatEntry(ListItem):
    def __init__(self, chat_id: str, chat_name: str, msg_count: int = 0):
        super().__init__()
        self.chat_id = chat_id
        self.chat_name = chat_name or chat_id
        self.msg_count = msg_count

    def compose(self):
        name = f"{self.chat_name}"
        sub_id = f"({self.chat_id})"
        badge = f" +{self.msg_count}条" if self.msg_count > 0 else " 空闲"
        badge_class = "badge" if self.msg_count > 0 else "idle"
        yield Static(
            f"[@click=app.select_chat('{self.chat_id}')]{name}[/] "
            f"[{sub_id}]{badge}",
            classes="entry_text",
        )


class ChatSidebar(Widget):
    selected = reactive("")

    class Selected(Message):
        def __init__(self, chat_id: str):
            self.chat_id = chat_id
            super().__init__()

    class AddChat(Message):
        pass

    class RemoveChat(Message):
        pass

    class ForceFlush(Message):
        pass

    def compose(self):
        yield ListView(id="chat_list")
        yield Static("[A]添加群 [R]移除群 [F]立即分析", id="sidebar_actions")

    def update_chats(self, chats: dict[str, int]):
        lst = self.query_one("#chat_list", ListView)
        existing = {item.chat_id: item for item in lst.children if isinstance(item, ChatEntry)}
        current_ids = set(chats.keys())

        for chat_id in current_ids - set(existing.keys()):
            entry = ChatEntry(chat_id, chat_id, chats[chat_id])
            lst.append(entry)

        for chat_id, entry in existing.items():
            if chat_id in current_ids:
                entry.msg_count = chats[chat_id]
                entry.refresh()

        for chat_id in existing.keys() - current_ids:
            entry = existing[chat_id]
            entry.remove()

        if self.selected and self.selected in chats:
            self._highlight_selected()

    def _highlight_selected(self):
        lst = self.query_one("#chat_list", ListView)
        for child in lst.children:
            if isinstance(child, ChatEntry) and child.chat_id == self.selected:
                child.add_class("highlight")
            else:
                child.remove_class("highlight")

    def on_list_view_selected(self, event: ListView.Selected):
        if isinstance(event.item, ChatEntry):
            self.selected = event.item.chat_id
            self._highlight_selected()
            self.post_message(self.Selected(self.selected))

    def key_a(self):
        self.post_message(self.AddChat())

    def key_r(self):
        if self.selected:
            self.post_message(self.RemoveChat())

    def key_f(self):
        if self.selected:
            self.post_message(self.ForceFlush())
```

- [ ] **Step 2: Commit**

```bash
git add src/tui/sidebar.py
git commit -m "feat: add TUI chat sidebar with status badges"
```

---

### Task 5: TUI 分析面板

**Files:**
- Create: `src/tui/analysis.py`

右侧面板，用 RichLog 渲染分析结果。

- [ ] **Step 1: 实现 analysis.py**

```python
from textual.widgets import Static, RichLog
from textual.widget import Widget
from textual.containers import Vertical

from src.models import AnalysisResult


class AnalysisPane(Widget):
    def compose(self):
        yield RichLog(id="analysis_log", highlight=True, markup=True)

    def show_result(self, result: AnalysisResult):
        log = self.query_one("#analysis_log", RichLog)
        log.clear()

        name = result.chat_name or result.chat_id
        log.write(f"[bold cyan]━━━ {name}[/bold cyan]")
        log.write("")

        if result.topic_summary:
            log.write(f"[bold yellow]话题摘要[/bold yellow]")
            log.write(f"  {result.topic_summary}")
            log.write("")

        if result.sentiment:
            log.write(f"[bold yellow]情绪[/bold yellow]")
            log.write(f"  {result.sentiment}")
            log.write("")

        if result.knowledge_cards:
            log.write(f"[bold yellow]知识卡[/bold yellow]")
            for card in result.knowledge_cards:
                log.write(f"  [dim]•[/dim] {card}")
            log.write("")

        if result.key_quotes:
            log.write(f"[bold yellow]关键引用[/bold yellow]")
            for quote in result.key_quotes:
                log.write(f"  [italic dim]> {quote}[/italic dim]")

    def show_placeholder(self):
        log = self.query_one("#analysis_log", RichLog)
        log.clear()
        log.write("[dim]← 选择群聊查看分析[/dim]")

    def show_error(self, chat_id: str, error: str):
        log = self.query_one("#analysis_log", RichLog)
        log.clear()
        log.write(f"[bold red]分析失败: {chat_id}[/bold red]")
        log.write(f"  {error}")
```

- [ ] **Step 2: Commit**

```bash
git add src/tui/analysis.py
git commit -m "feat: add TUI analysis display panel"
```

---

### Task 6: TUI 设置弹窗

**Files:**
- Create: `src/tui/settings.py`

Modal 弹窗，可修改间隔、模型、白名单等。

- [ ] **Step 1: 实现 settings.py**

```python
from textual.screen import ModalScreen
from textual.widgets import Input, Button, Label, Static, ListView, ListItem
from textual.containers import Vertical, Horizontal
from textual.message import Message


class SettingsScreen(ModalScreen[dict]):
    class ApplySettings(Message):
        def __init__(self, settings: dict, save_to_file: bool):
            self.settings = settings
            self.save_to_file = save_to_file
            super().__init__()

    def __init__(self, current: dict, whitelist: list[str]):
        super().__init__()
        self._current = current
        self._whitelist = whitelist[:]

    def compose(self):
        with Vertical():
            yield Static("[bold cyan]设置[/bold cyan]")
            with Horizontal():
                yield Label("Flush 间隔(秒)", classes="setting_label")
                yield Input(
                    value=str(self._current.get("flush_interval", 120)),
                    id="flush_interval",
                    placeholder="120",
                )
            with Horizontal():
                yield Label("Model", classes="setting_label")
                yield Input(
                    value=str(self._current.get("model", "")),
                    id="model",
                )
            with Horizontal():
                yield Label("API Base URL", classes="setting_label")
                yield Input(
                    value=str(self._current.get("base_url", "")),
                    id="base_url",
                )
            with Horizontal():
                yield Label("API Key", classes="setting_label")
                yield Input(
                    value=str(self._current.get("api_key", "")),
                    id="api_key",
                    password=True,
                )
            yield Static("白名单 [dim](Escape 关闭)[/dim]")
            yield ListView(
                *[ListItem(Static(cid)) for cid in self._whitelist],
                id="whitelist_view",
            )
            with Horizontal():
                yield Input(placeholder="输入群号添加", id="add_chat_input")
                yield Button("添加", id="add_chat_btn")
            with Horizontal(id="settings_buttons"):
                yield Button("保存到 config.yaml", id="save_btn", variant="primary")
                yield Button("仅运行时生效", id="apply_btn")
                yield Button("取消", id="cancel_btn")

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "cancel_btn":
            self.dismiss({})
            return

        settings = {
            "flush_interval": self.query_one("#flush_interval", Input).value,
            "model": self.query_one("#model", Input).value,
            "base_url": self.query_one("#base_url", Input).value,
            "api_key": self.query_one("#api_key", Input).value,
            "whitelist": self._whitelist,
        }
        save = event.button.id == "save_btn"

        if event.button.id == "add_chat_btn":
            new_id = self.query_one("#add_chat_input", Input).value.strip()
            if new_id and new_id not in self._whitelist:
                self._whitelist.append(new_id)
                lst = self.query_one("#whitelist_view", ListView)
                lst.append(ListItem(Static(new_id)))
                self.query_one("#add_chat_input", Input).value = ""
            return

        if event.button.id in ("save_btn", "apply_btn"):
            self.dismiss(settings)

    def on_list_view_selected(self, event: ListView.Selected):
        if event.item and hasattr(event.item, "children"):
            cid = str(event.item.query_one(Static).renderable)
            if cid in self._whitelist:
                self._whitelist.remove(cid)
                event.item.remove()
```

- [ ] **Step 2: Commit**

```bash
git add src/tui/settings.py
git commit -m "feat: add TUI settings modal screen"
```

---

### Task 7: TUI 主 App 与事件总线

**Files:**
- Create: `src/tui/app.py`

主 Textual App，布线所有组件，管理 flush timer、分析事件、设置变更。

- [ ] **Step 1: 实现 app.py**

```python
import logging
from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Header, Footer, Static
from textual import work

from src.models import AppConfig, AnalysisResult
from src.buffer import MessageBuffer
from src.analyzer import Analyzer
from src.output import OutputWriter
from src.config import save_config
from src.tui.sidebar import ChatSidebar
from src.tui.analysis import AnalysisPane
from src.tui.settings import SettingsScreen

logger = logging.getLogger(__name__)


class QQChatAnalyzer(App):
    CSS_PATH = "src/tui/theme.tcss"
    BINDINGS = [
        ("q", "quit", "退出"),
        ("s", "open_settings", "设置"),
    ]

    def __init__(
        self,
        config: AppConfig,
        buffer: MessageBuffer,
        analyzer: Analyzer,
        output_writer: OutputWriter,
    ):
        super().__init__()
        self._cfg = config
        self._buffer = buffer
        self._analyzer = analyzer
        self._output = output_writer
        self._results: dict[str, AnalysisResult] = {}

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield ChatSidebar(id="sidebar")
            yield AnalysisPane(id="analysis")
        yield Footer()

    def on_mount(self):
        self.set_interval(
            self._cfg.buffer.flush_interval,
            self._tick_flush,
        )
        self.set_interval(3, self._tick_status)
        sidebar = self.query_one(ChatSidebar)
        sidebar.update_chats(self._buffer.status())

    @work(exclusive=False)
    async def _tick_flush(self):
        batches = await self._buffer.flush()
        if not batches:
            return

        for (chat_type, chat_id), messages in batches.items():
            try:
                result = await self._analyzer.analyze(messages, chat_name=chat_id)
                if result is None:
                    continue
                self._results[chat_id] = result
                self._output.write(
                    result,
                    [{"nickname": m.nickname, "text": m.text, "time": m.time} for m in messages],
                )
                sidebar = self.query_one(ChatSidebar)
                if sidebar.selected == chat_id:
                    self._show_result(chat_id)
                sidebar.update_chats(self._buffer.status())
            except Exception:
                logger.exception(f"Analysis failed for {chat_type}:{chat_id}")

    @work(exclusive=False)
    async def _tick_status(self):
        self.query_one(ChatSidebar).update_chats(self._buffer.status())

    def _show_result(self, chat_id: str):
        pane = self.query_one(AnalysisPane)
        if chat_id in self._results:
            pane.show_result(self._results[chat_id])
        else:
            pane.show_placeholder()

    def on_chat_sidebar_selected(self, event: ChatSidebar.Selected):
        self._show_result(event.chat_id)

    def on_chat_sidebar_add_chat(self):
        from textual.screen import Screen
        from textual.widgets import Input, Button

        class AddChatScreen(Screen[str]):
            def compose(self):
                yield Static("[bold]输入群号[/bold]")
                yield Input(placeholder="群号", id="chat_input")
                yield Button("添加", id="add_btn")
                yield Button("取消", id="cancel_btn")

            def on_button_pressed(self, event: Button.Pressed):
                if event.button.id == "add_btn":
                    val = self.query_one("#chat_input", Input).value.strip()
                    if val:
                        self.dismiss(val)
                elif event.button.id == "cancel_btn":
                    self.dismiss("")

        self.push_screen(AddChatScreen(), self._on_add_chat_done)

    def _on_add_chat_done(self, chat_id: str | None):
        if chat_id and chat_id not in self._cfg.filter.whitelist:
            self._cfg.filter.whitelist.append(chat_id)
            self.notify(f"已添加群 {chat_id}")
            self.query_one(ChatSidebar).update_chats(self._buffer.status())

    def on_chat_sidebar_remove_chat(self):
        sidebar = self.query_one(ChatSidebar)
        if sidebar.selected and sidebar.selected in self._cfg.filter.whitelist:
            self._cfg.filter.whitelist.remove(sidebar.selected)

    def on_chat_sidebar_force_flush(self):
        sidebar = self.query_one(ChatSidebar)
        if sidebar.selected:
            self._force_flush_one(sidebar.selected)

    @work(exclusive=False)
    async def _force_flush_one(self, chat_id: str):
        batches = await self._buffer.flush_one("group", chat_id)
        if not batches:
            self.notify(f"群 {chat_id} 当前无待分析消息", severity="information")
            return
        for (_ct, _cid), messages in batches.items():
            try:
                result = await self._analyzer.analyze(messages, chat_name=chat_id)
                if result is None:
                    return
                self._results[chat_id] = result
                self._output.write(
                    result,
                    [{"nickname": m.nickname, "text": m.text, "time": m.time} for m in messages],
                )
                self._show_result(chat_id)
                self.query_one(ChatSidebar).update_chats(self._buffer.status())
            except Exception:
                logger.exception(f"Force flush failed for {chat_id}")

    @work(exclusive=False)
    async def action_open_settings(self):
        current = {
            "flush_interval": self._cfg.buffer.flush_interval,
            "model": self._cfg.llm.model,
            "base_url": self._cfg.llm.base_url,
            "api_key": self._cfg.llm.api_key,
        }
        whitelist = self._cfg.filter.whitelist[:]
        result = await self.push_screen_wait(SettingsScreen(current, whitelist))
        if not result:
            return

        self._cfg.buffer.flush_interval = int(result.get("flush_interval", 120))
        self._cfg.llm.model = result.get("model", self._cfg.llm.model)
        self._cfg.llm.base_url = result.get("base_url", self._cfg.llm.base_url)
        self._cfg.llm.api_key = result.get("api_key", self._cfg.llm.api_key)
        self._cfg.filter.whitelist = result.get("whitelist", [])
        save = result.get("_save", False)

        if save:
            save_config(self._cfg)

        self._analyzer = Analyzer(self._cfg.llm)
        self.notify("设置已更新" + (" 并保存到 config.yaml" if save else " (运行时)"))

    def action_quit(self):
        self.exit()
```

- [ ] **Step 2: Commit**

```bash
git add src/tui/app.py
git commit -m "feat: add TUI main App with event bus and flush scheduler"
```

---

### Task 8: 改造 main.py 入口

**Files:**
- Modify: `src/main.py`

用 Textual App 替换原来纯 asyncio 的 main()。

- [ ] **Step 1: 重写 main.py**

```python
import asyncio
import logging
import signal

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

    async def _start_ws():
        await connect_ws(
            config.ws.url,
            config.ws.access_token,
            buffer,
            config.filter.whitelist,
        )

    asyncio.get_event_loop().create_task(_start_ws())

    logger.info(f"QQ Chat Analyzer TUI starting, ws={config.ws.url}, model={config.llm.model}")
    app.run()


if __name__ == "__main__":
    run()
```

- [ ] **Step 2: Commit**

```bash
git add src/main.py
git commit -m "feat: migrate main entry to Textual TUI App"
```

---

### Task 9: 集成验证

- [ ] **Step 1: 跑全部已有单元测试**

```bash
source venv/bin/activate && python -m pytest tests/ -v
```
Expected: 14 PASS

- [ ] **Step 2: 验证 TUI 能启动（无实际 QQ 连接时布局正常）**

```bash
source venv/bin/activate && timeout 8 python run.py 2>&1 || true
```
Expected: Textual 界面出现（header/sidebar/analysis 布局渲染正确），8 秒后退出。WebSocket 连不上不会阻断 UI。

- [ ] **Step 3: Commit**

```bash
git add -A && git commit -m "chore: integration verification for TUI"
```

---

## 任务依赖图

```
Task 1 (依赖/骨架)
  ├── Task 2 (buffer status) ──────────────────────┐
  ├── Task 3 (config save) ────────────────────────┤
  ├── Task 4 (sidebar) ────────────────────────────┤
  ├── Task 5 (analysis pane) ──────────────────────┤
  ├── Task 6 (settings modal) ─────────────────────┤
  └───────────────────────────────────────────────► Task 7 (app)
                                                         │
                                                         ▼
                                                    Task 8 (main)
                                                         │
                                                         ▼
                                                    Task 9 (验证)
```

Task 2-6 可并行。Task 7 依赖 2-6 全部。Task 8 依赖 7。
