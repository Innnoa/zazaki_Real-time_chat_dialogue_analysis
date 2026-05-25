from textual.screen import ModalScreen
from textual.widgets import Input, Button, Label, Static, ListView, ListItem
from textual.containers import Vertical, Horizontal


class SettingsScreen(ModalScreen[dict]):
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
            yield Static("白名单")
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

        if event.button.id == "add_chat_btn":
            new_id = self.query_one("#add_chat_input", Input).value.strip()
            if new_id and new_id not in self._whitelist:
                self._whitelist.append(new_id)
                lst = self.query_one("#whitelist_view", ListView)
                lst.append(ListItem(Static(new_id)))
                self.query_one("#add_chat_input", Input).value = ""
            return

        if event.button.id in ("save_btn", "apply_btn"):
            settings = {
                "flush_interval": self.query_one("#flush_interval", Input).value,
                "model": self.query_one("#model", Input).value,
                "base_url": self.query_one("#base_url", Input).value,
                "api_key": self.query_one("#api_key", Input).value,
                "whitelist": self._whitelist,
                "_save": event.button.id == "save_btn",
            }
            self.dismiss(settings)

    def on_list_view_selected(self, event: ListView.Selected):
        if event.item and hasattr(event.item, "children"):
            for child in event.item.children:
                if isinstance(child, Static):
                    cid = str(child.renderable)
                    if cid in self._whitelist:
                        self._whitelist.remove(cid)
                        event.item.remove()
                        break
