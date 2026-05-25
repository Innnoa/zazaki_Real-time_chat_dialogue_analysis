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
