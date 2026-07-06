from dataclasses import dataclass, field


@dataclass
class Message:
    message_id: str
    user_id: str
    nickname: str
    chat_type: str
    chat_id: str
    text: str
    time: int


@dataclass
class AnalysisResult:
    chat_type: str
    chat_id: str
    chat_name: str
    topic_summary: str
    sentiment: str
    knowledge: list[str] = field(default_factory=list)
    intel: list[str] = field(default_factory=list)
    hot_takes: list[str] = field(default_factory=list)
    memes: list[str] = field(default_factory=list)
    key_quotes: list[str] = field(default_factory=list)
    raw_output: str = ""


@dataclass
class LearnResult:
    chat_type: str
    chat_id: str
    chat_name: str
    topic: str = ""
    concepts: list[str] = field(default_factory=list)
    code_snippets: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    insights: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)


@dataclass
class WSConfig:
    url: str = "ws://localhost:3001"
    access_token: str = ""
    http_url: str = "http://localhost:3000"
    http_token: str = ""


@dataclass
class BufferConfig:
    flush_interval: int = 120


@dataclass
class LLMConfig:
    provider: str = "openai_compatible"
    base_url: str = "https://api.deepseek.com"
    api_key: str = ""
    model: str = "deepseek-chat"
    max_tokens: int = 4096
    temperature: float = 0.3


@dataclass
class FilterConfig:
    whitelist: list[str] = field(default_factory=list)


@dataclass
class OutputConfig:
    data_dir: str = "data"


@dataclass
class ControlConfig:
    port: int = 8899


@dataclass
class TGConfig:
    enabled: bool = False
    api_id: int = 0
    api_hash: str = ""
    phone: str = ""


@dataclass
class SummaryContext:
    chat_type: str
    chat_id: str
    topic_summary: str = ""
    knowledge: list[str] = field(default_factory=list)
    intel: list[str] = field(default_factory=list)
    hot_takes: list[str] = field(default_factory=list)
    memes: list[str] = field(default_factory=list)
    sentiment: str = ""
    updated_at: float = 0


@dataclass
class AppConfig:
    ws: WSConfig = field(default_factory=WSConfig)
    buffer: BufferConfig = field(default_factory=BufferConfig)
    filter: FilterConfig = field(default_factory=FilterConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    tg: TGConfig = field(default_factory=TGConfig)
