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
