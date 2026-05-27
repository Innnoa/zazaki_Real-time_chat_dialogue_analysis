import json
import pytest
from unittest.mock import AsyncMock, patch
from src.analyzer import Analyzer, build_analysis_prompt
from src.models import Message, LLMConfig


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
