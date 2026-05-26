import os
import re
import sys
from pathlib import Path

import yaml

from src.models import AppConfig, WSConfig, BufferConfig, FilterConfig, LLMConfig, OutputConfig, ControlConfig, TGConfig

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
    filter_raw = raw.get("filter", {})
    llm_raw = raw.get("llm", {})
    output_raw = raw.get("output", {})
    control_raw = raw.get("control", {})
    tg_raw = raw.get("tg", {})

    ws = WSConfig(
        url=ws_raw.get("url", "ws://localhost:3001"),
        access_token=_expand_env(ws_raw.get("access_token", "")),
        http_url=ws_raw.get("http_url", "http://localhost:3000"),
        http_token=_expand_env(ws_raw.get("http_token", "")),
    )
    buffer = BufferConfig(flush_interval=buffer_raw.get("flush_interval", 120))
    llm = LLMConfig(
        provider=llm_raw.get("provider", "openai_compatible"),
        base_url=llm_raw.get("base_url", "https://api.deepseek.com"),
        api_key=_expand_env(llm_raw.get("api_key", "")),
        model=llm_raw.get("model", "deepseek-chat"),
        max_tokens=llm_raw.get("max_tokens", 2048),
        temperature=float(llm_raw.get("temperature", 0.3)),
    )
    filter_cfg = FilterConfig(
        whitelist=[str(i) for i in filter_raw.get("whitelist", [])],
    )
    output = OutputConfig(data_dir=output_raw.get("data_dir", "data"))
    control = ControlConfig(port=control_raw.get("port", 8899))
    tg = TGConfig(
        enabled=tg_raw.get("enabled", False),
        api_id=tg_raw.get("api_id", 0),
        api_hash=tg_raw.get("api_hash", ""),
        phone=tg_raw.get("phone", ""),
    )

    return AppConfig(ws=ws, buffer=buffer, filter=filter_cfg, llm=llm, output=output, control=control, tg=tg)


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
        "control": {
            "port": config.control.port,
        },
    }
    with open(path, "w") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
