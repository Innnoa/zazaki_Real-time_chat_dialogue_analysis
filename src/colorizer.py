import hashlib
import re

COLORS = [
    "#f0c040", "#7ee787", "#d2a8ff", "#ffa657", "#58a6ff",
    "#ff7b72", "#a5d6ff", "#56d364", "#f778ba", "#79c0ff",
    "#e3b341", "#3fb950", "#db6d28", "#bc8cff", "#39d353",
]

_NAME_RE = re.compile(r"@(\S+)")


def colorize(text: str) -> str:
    def _replace(m):
        name = m.group(1)
        h = int(hashlib.md5(name.encode()).hexdigest(), 16)
        color = COLORS[h % len(COLORS)]
        return f"[bold {color}]@{name}[/bold {color}]"
    return _NAME_RE.sub(_replace, text)
