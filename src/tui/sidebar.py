from textual.widgets import Static, ListView, ListItem
from textual.widget import Widget
from textual.reactive import reactive
from textual.message import Message


class ChatEntry(ListItem):
    def __init__(self, chat_id: str, chat_name: str, msg_count: int = 0):
        super().__init__()
        self.chat_id = chat_id
        self.chat_name = chat_name or chat_id
        self.msg_count = msg_count

    def compose(self):
        self._label = Static(self._build_text())
        yield self._label

    def _build_text(self):
        if self.msg_count > 0:
            return f"{self.chat_name}  [bold #58a6ff]{self.msg_count}[/bold #58a6ff]"
        return f"{self.chat_name}  [#484f58]idle[/#484f58]"

    def refresh_display(self):
        if hasattr(self, "_label") and self._label:
            self._label.update(self._build_text())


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

    def update_chats(self, chats: dict[str, tuple[str, int]]):
        lst = self.query_one("#chat_list", ListView)
        existing = {}
        for item in lst.children:
            if isinstance(item, ChatEntry):
                existing[item.chat_id] = item
        current_ids = set(chats.keys())

        for chat_id in current_ids - set(existing.keys()):
            name, count = chats[chat_id]
            entry = ChatEntry(chat_id, name, count)
            lst.append(entry)

        for chat_id, entry in existing.items():
            if chat_id in current_ids:
                name, count = chats[chat_id]
                entry.chat_name = name
                entry.msg_count = count
                entry.refresh_display()

        for chat_id in set(existing.keys()) - current_ids:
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
