import logging
from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Header, Footer
from textual import work

from src.models import AppConfig, AnalysisResult
from src.buffer import MessageBuffer
from src.analyzer import Analyzer
from src.output import OutputWriter
from src.config import save_config
from src.ws_listener import connect_ws
from src.name_resolver import NameResolver
from src.tui.sidebar import ChatSidebar
from src.tui.analysis import AnalysisPane
from src.tui.settings import SettingsScreen

logger = logging.getLogger(__name__)


class QQChatAnalyzer(App):
    CSS_PATH = "theme.tcss"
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
        self._resolver = NameResolver(config.ws.http_url, config.ws.access_token)
        self._chat_names: dict[str, str] = {}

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
        self.run_worker(self._start_ws(), exclusive=False)
        sidebar = self.query_one(ChatSidebar)
        sidebar.update_chats(self._buffer.status())

    async def _start_ws(self):
        await connect_ws(
            self._cfg.ws.url,
            self._cfg.ws.access_token,
            self._buffer,
            self._cfg.filter.whitelist,
        )

    async def _build_chat_status(self):
        raw = self._buffer.status()
        result = {}
        for chat_id, count in raw.items():
            if chat_id not in self._chat_names:
                self._chat_names[chat_id] = await self._resolver.get_group_name(chat_id)
            name = self._chat_names.get(chat_id, chat_id)
            result[chat_id] = (name, count)
        return result

    def _get_chat_name(self, chat_id: str) -> str:
        return self._chat_names.get(chat_id, chat_id)

    @work(exclusive=False)
    async def _tick_flush(self):
        batches = await self._buffer.flush()
        if not batches:
            return

        for (chat_type, chat_id), messages in batches.items():
            name = self._get_chat_name(chat_id)
            try:
                result = await self._analyzer.analyze(messages, chat_name=name)
                if result is None:
                    continue
                result.chat_name = name
                self._results[chat_id] = result
                self._output.write(
                    result,
                    [
                        {"nickname": m.nickname, "text": m.text, "time": m.time}
                        for m in messages
                    ],
                )
                sidebar = self.query_one(ChatSidebar)
                if sidebar.selected == chat_id:
                    self._show_result(chat_id)
                status = await self._build_chat_status()
                sidebar.update_chats(status)
            except Exception:
                logger.exception(f"Analysis failed for {chat_type}:{chat_id}")

    @work(exclusive=False)
    async def _tick_status(self):
        status = await self._build_chat_status()
        self.query_one(ChatSidebar).update_chats(status)

    def _show_result(self, chat_id: str):
        pane = self.query_one(AnalysisPane)
        if chat_id in self._results:
            pane.show_result(self._results[chat_id])
        else:
            pane.show_placeholder()

    def on_chat_sidebar_selected(self, event: ChatSidebar.Selected):
        self._show_result(event.chat_id)

    def on_chat_sidebar_add_chat(self):
        self.push_screen(AddChatScreen(), self._on_add_chat_done)

    def _on_add_chat_done(self, chat_id: str | None):
        if chat_id and chat_id not in self._cfg.filter.whitelist:
            self._cfg.filter.whitelist.append(chat_id)
            self.notify(f"已添加群 {chat_id}")
            self.refresh_sidebar()

    def on_chat_sidebar_remove_chat(self):
        sidebar = self.query_one(ChatSidebar)
        if sidebar.selected and sidebar.selected in self._cfg.filter.whitelist:
            self._cfg.filter.whitelist.remove(sidebar.selected)
            self.notify(f"已移除群 {sidebar.selected}")
            self.refresh_sidebar()

    def refresh_sidebar(self):
        raw = self._buffer.status()
        status = {}
        for chat_id, count in raw.items():
            name = self._chat_names.get(chat_id, chat_id)
            status[chat_id] = (name, count)
        self.query_one(ChatSidebar).update_chats(status)

    def on_chat_sidebar_force_flush(self):
        sidebar = self.query_one(ChatSidebar)
        if sidebar.selected:
            self._force_flush_one(sidebar.selected)

    @work(exclusive=False)
    async def _force_flush_one(self, chat_id: str):
        batches = await self._buffer.flush_one("group", chat_id)
        if not batches:
            name = self._get_chat_name(chat_id)
            self.notify(f"群 {name} 当前无待分析消息", severity="information")
            return
        for (_ct, _cid), messages in batches.items():
            name = self._get_chat_name(chat_id)
            try:
                result = await self._analyzer.analyze(messages, chat_name=name)
                if result is None:
                    return
                result.chat_name = name
                self._results[chat_id] = result
                self._output.write(
                    result,
                    [
                        {"nickname": m.nickname, "text": m.text, "time": m.time}
                        for m in messages
                    ],
                )
                self._show_result(chat_id)
                status = await self._build_chat_status()
                self.query_one(ChatSidebar).update_chats(status)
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
        msg = "设置已更新"
        if save:
            msg += " 并保存到 config.yaml"
        else:
            msg += " (运行时)"
        self.notify(msg)

    def action_quit(self):
        self.exit()


from textual.screen import Screen
from textual.widgets import Input, Button, Static
from textual.containers import Vertical


class AddChatScreen(Screen[str]):
    def compose(self):
        with Vertical():
            yield Static("[bold]输入群号[/bold]")
            yield Input(placeholder="群号", id="chat_input")
            with Horizontal():
                yield Button("添加", id="add_btn", variant="primary")
                yield Button("取消", id="cancel_btn")

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "add_btn":
            val = self.query_one("#chat_input", Input).value.strip()
            if val:
                self.dismiss(val)
        elif event.button.id == "cancel_btn":
            self.dismiss("")
