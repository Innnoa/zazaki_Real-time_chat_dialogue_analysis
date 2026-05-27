import json
import os
import tempfile
from datetime import datetime, timezone, timedelta

from src.output import OutputWriter, format_console
from src.models import AnalysisResult

LOCAL_TZ = timezone(timedelta(hours=8))


def test_format_console():
    result = AnalysisResult(
        chat_type="group",
        chat_id="111",
        chat_name="测试群",
        topic_summary="讨论天气",
        sentiment="积极",
        knowledge=["今天天气好"],
        intel=[],
        hot_takes=[],
        memes=[],
        key_quotes=["今天天气真好 —Alice"],
    )
    output = format_console(result)
    assert "测试群" in output
    assert "讨论天气" in output
    assert "积极" in output
    assert "今天天气好" in output


def test_write_files():
    result = AnalysisResult(
        chat_type="group",
        chat_id="111",
        chat_name="测试群",
        topic_summary="讨论项目进度",
        sentiment="中性",
        knowledge=["待办: 明天提交 PR"],
        intel=[],
        hot_takes=[],
        memes=[],
        key_quotes=["我明天提交 —Bob"],
    )
    messages = [
        {"nickname": "Alice", "text": "进度怎么样？", "time": "12:00:00"},
        {"nickname": "Bob", "text": "我明天提交 PR", "time": "12:01:00"},
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        writer = OutputWriter(data_dir=tmpdir)
        writer.write(result, messages)

        today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
        md_file = os.path.join(tmpdir, today, "111.md")
        jsonl_file = os.path.join(tmpdir, today, "111_raw.jsonl")

        assert os.path.exists(md_file)
        assert os.path.exists(jsonl_file)

        with open(md_file) as f:
            content = f.read()
            assert "讨论项目进度" in content
            assert "明天提交 PR" in content

        with open(jsonl_file) as f:
            lines = f.readlines()
            assert len(lines) == 2


def test_output_directory_auto_created(tmp_path):
    data_dir = tmp_path / "nested" / "data"
    writer = OutputWriter(data_dir=str(data_dir))
    result = AnalysisResult(
        chat_type="private",
        chat_id="333",
        chat_name="私聊",
        topic_summary="test",
        sentiment="",
        knowledge=[],
        intel=[],
        hot_takes=[],
        memes=[],
        key_quotes=[],
    )
    writer.write(result, [])
    assert data_dir.exists()
