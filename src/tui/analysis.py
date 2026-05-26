from textual.widgets import RichLog
from textual.widget import Widget

from src.models import AnalysisResult


class AnalysisPane(Widget):
    def compose(self):
        yield RichLog(id="analysis_log", highlight=True, markup=True)

    def show_result(self, result: AnalysisResult):
        log = self.query_one("#analysis_log", RichLog)
        log.clear()

        name = result.chat_name or result.chat_id
        log.write(f"[bold #58a6ff]━━━ {name} ━━━[/bold #58a6ff]")
        log.write("")

        if result.topic_summary:
            log.write(f"[bold #f0c040]▸ 话题摘要[/bold #f0c040]")
            log.write(f"  {result.topic_summary}")
            log.write("")

        if result.sentiment:
            log.write(f"[bold #7ee787]▸ 情绪[/bold #7ee787]")
            log.write(f"  {result.sentiment}")
            log.write("")

        if result.knowledge_cards:
            log.write(f"[bold #d2a8ff]▸ 知识卡[/bold #d2a8ff]")
            for card in result.knowledge_cards:
                log.write(f"  [#8b949e]•[/#8b949e] {card}")
            log.write("")

        if result.key_quotes:
            log.write(f"[bold #ffa657]▸ 关键引用[/bold #ffa657]")
            for quote in result.key_quotes:
                log.write(f"  [#6e7681 italic]> {quote}[/#6e7681 italic]")

    def show_placeholder(self):
        log = self.query_one("#analysis_log", RichLog)
        log.clear()
        log.write("\n\n")
        log.write("  [#484f58]◀ 选择群聊查看分析[/#484f58]", width=80)

    def show_error(self, chat_id: str, error: str):
        log = self.query_one("#analysis_log", RichLog)
        log.clear()
        log.write(f"[bold #f85149]✘ 分析失败: {chat_id}[/bold #f85149]")
        log.write(f"  {error}")
