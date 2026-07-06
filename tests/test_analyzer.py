import json
import pytest
from unittest.mock import AsyncMock, patch
from src.analyzer import Analyzer, build_analysis_prompt
from src.models import Message, LLMConfig, SummaryContext


def make_msg(
    chat_type="group", chat_id="111", user_id="123", nickname="Alice", text="hello"
):
    return Message(
        message_id="1",
        user_id=user_id,
        nickname=nickname,
        chat_type=chat_type,
        chat_id=chat_id,
        text=text,
        time=1000,
    )


class MockResponse:
    def __init__(self, content):
        self.choices = [type("Choice", (), {"message": type("Msg", (), {"content": content})()})]


def test_build_analysis_prompt():
    messages = [
        make_msg(nickname="Alice", text="今天天气真好"),
        make_msg(nickname="Bob", text="是啊，适合出去玩"),
    ]
    prompt = build_analysis_prompt(messages)
    assert "Alice" in prompt
    assert "Bob" in prompt
    assert "今天天气真好" in prompt
    assert "是啊，适合出去玩" in prompt


@pytest.mark.asyncio
async def test_analyze_success():
    config = LLMConfig(api_key="sk-test", model="deepseek-chat")

    response_json = json.dumps(
        {
            "topic_summary": "Alice 和 Bob 在讨论天气",
            "sentiment": "两人情绪积极愉快",
            "knowledge": ["今天天气好"],
            "intel": [],
            "hot_takes": [],
            "memes": [],
            "key_quotes": ["今天天气真好 —Alice"],
        }
    )

    with patch(
        "src.analyzer.AsyncOpenAI"
    ) as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.chat.completions.create = AsyncMock(
            return_value=MockResponse(response_json)
        )

        analyzer = Analyzer(config)
        messages = [make_msg(nickname="Alice", text="今天天气真好")]
        result = await analyzer.analyze(messages, chat_name="测试群")

        assert result.chat_type == "group"
        assert result.chat_id == "111"
        assert result.chat_name == "测试群"
        assert "天气" in result.topic_summary
        assert result.sentiment
        assert len(result.knowledge) > 0
        assert len(result.key_quotes) > 0


def test_build_analysis_prompt_with_summary_context():
    ctx = SummaryContext(
        chat_type="group",
        chat_id="111",
        topic_summary="上一轮讨论了游戏机制",
        sentiment="积极",
        knowledge=["XX技能说明", "YY物品来源"],
        intel=["活动到本周日"],
        hot_takes=["对削弱不满"],
        memes=["狗叫局"],
    )
    messages = [
        make_msg(nickname="Alice", text="新版本更新了什么"),
    ]
    prompt = build_analysis_prompt(messages, summary_ctx=ctx)
    assert "累计分析摘要" in prompt
    assert "上一轮讨论了游戏机制" in prompt
    assert "XX技能说明" in prompt
    assert "活动到本周日" in prompt
    assert "对削弱不满" in prompt
    assert "新版本更新了什么" in prompt


@pytest.mark.asyncio
async def test_analyze_with_summary_context():
    config = LLMConfig(api_key="sk-test", model="deepseek-chat")

    response_json = json.dumps({
        "topic_summary": "Alice 询问游戏更新",
        "sentiment": "好奇",
        "knowledge": ["新版本内容"],
        "intel": [],
        "hot_takes": [],
        "memes": [],
        "key_quotes": ["更新了什么 —Alice"],
    })

    with patch("src.analyzer.AsyncOpenAI") as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.chat.completions.create = AsyncMock(return_value=MockResponse(response_json))

        analyzer = Analyzer(config)
        ctx = SummaryContext(
            chat_type="group", chat_id="111",
            topic_summary="之前讨论了XX",
            knowledge=["旧知识"],
            intel=[], hot_takes=[], memes=[],
        )
        messages = [make_msg(nickname="Alice", text="新版本更新了什么")]
        result = await analyzer.analyze(messages, chat_name="测试群", summary_ctx=ctx)

        assert result.chat_type == "group"
        assert "更新" in result.topic_summary
        assert len(result.knowledge) > 0
