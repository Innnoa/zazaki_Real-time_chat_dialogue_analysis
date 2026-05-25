import pytest
from src.buffer import MessageBuffer
from src.models import Message


def make_msg(chat_type="group", chat_id="111", user_id="123", text="hello"):
    return Message(
        message_id="1",
        user_id=user_id,
        nickname="TestUser",
        chat_type=chat_type,
        chat_id=chat_id,
        text=text,
        time=1000,
    )


@pytest.mark.asyncio
async def test_add_and_flush():
    buffer = MessageBuffer()
    msg1 = make_msg(text="hello")
    msg2 = make_msg(text="world")

    buffer.add(msg1)
    buffer.add(msg2)

    flushed = await buffer.flush()

    assert ("group", "111") in flushed
    assert len(flushed[("group", "111")]) == 2
    assert flushed[("group", "111")][0].text == "hello"
    assert flushed[("group", "111")][1].text == "world"


@pytest.mark.asyncio
async def test_multiple_chats():
    buffer = MessageBuffer()
    buffer.add(make_msg(chat_type="group", chat_id="111", text="g1"))
    buffer.add(make_msg(chat_type="private", chat_id="222", text="p1"))
    buffer.add(make_msg(chat_type="group", chat_id="111", text="g2"))

    flushed = await buffer.flush()

    assert len(flushed) == 2
    assert len(flushed[("group", "111")]) == 2
    assert len(flushed[("private", "222")]) == 1


@pytest.mark.asyncio
async def test_flush_clears_buffer():
    buffer = MessageBuffer()
    buffer.add(make_msg())

    await buffer.flush()
    flushed_again = await buffer.flush()

    assert len(flushed_again) == 0


@pytest.mark.asyncio
async def test_buffer_initial_state():
    buffer = MessageBuffer()
    flushed = await buffer.flush()
    assert flushed == {}


@pytest.mark.asyncio
async def test_status_returns_chat_summaries():
    buffer = MessageBuffer()
    buffer.add(make_msg(chat_id="111", text="msg1"))
    buffer.add(make_msg(chat_id="111", text="msg2"))
    buffer.add(make_msg(chat_id="222", text="msg3"))

    status = buffer.status()
    assert len(status) == 2
    assert status["111"] == 2
    assert status["222"] == 1


@pytest.mark.asyncio
async def test_flush_one_returns_single_chat():
    buffer = MessageBuffer()
    buffer.add(make_msg(chat_id="111", text="a"))
    buffer.add(make_msg(chat_id="222", text="b"))

    results = await buffer.flush_one("group", "111")
    assert len(results) == 1
    assert ("group", "111") in results
    assert len(results[("group", "111")]) == 1

    remaining = await buffer.flush()
    assert ("group", "222") in remaining
    assert ("group", "111") not in remaining
