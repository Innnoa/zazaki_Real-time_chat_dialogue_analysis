import hashlib
import re

COLORS = [
    "#f5c2e7", "#cba6f7", "#89b4fa", "#94e2d5", "#a6e3a1",
    "#fab387", "#f9e2af", "#f38ba8", "#74c7ec", "#b4befe",
    "#eba0ac", "#89dceb", "#f5e0dc", "#f2cdcd", "#a6adc8",
]

_NAME_RE = re.compile(r"@(\S+)")


def colorize(text: str) -> str:
    def _replace(m):
        name = m.group(1)
        h = int(hashlib.md5(name.encode()).hexdigest(), 16)
        color = COLORS[h % len(COLORS)]
        return f"[bold {color}]@{name}[/bold {color}]"
    return _NAME_RE.sub(_replace, text)
