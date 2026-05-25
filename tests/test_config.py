import os
import tempfile

import pytest
from src.config import load_config, save_config


def test_load_config_with_env_var_expansion():
    yaml_content = """
ws:
  url: "ws://localhost:9999"
buffer:
  flush_interval: 60
llm:
  provider: "openai_compatible"
  base_url: "https://api.deepseek.com"
  api_key: "${TEST_API_KEY}"
  model: "deepseek-chat"
  max_tokens: 2048
  temperature: 0.3
output:
  data_dir: "data"
"""
    os.environ["TEST_API_KEY"] = "sk-test-123"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        tmp_path = f.name

    try:
        config = load_config(tmp_path)
        assert config.ws.url == "ws://localhost:9999"
        assert config.buffer.flush_interval == 60
        assert config.llm.api_key == "sk-test-123"
        assert config.llm.model == "deepseek-chat"
    finally:
        os.unlink(tmp_path)
        del os.environ["TEST_API_KEY"]


def test_load_config_defaults():
    yaml_content = """
ws:
  url: "ws://localhost:4000"
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        tmp_path = f.name

    try:
        config = load_config(tmp_path)
        assert config.buffer.flush_interval == 120
        assert config.llm.model == "deepseek-chat"
    finally:
        os.unlink(tmp_path)


def test_load_config_missing_file():
    with pytest.raises(SystemExit):
        load_config("/nonexistent/config.yaml")


def test_save_and_reload_config():
    yaml_content = """
ws:
  url: "ws://localhost:9999"
  access_token: "test_token"
filter:
  whitelist: ["111", "222"]
buffer:
  flush_interval: 60
llm:
  model: "test-model"
  base_url: "http://test/api"
  api_key: "sk-test"
  max_tokens: 2048
  temperature: 0.3
output:
  data_dir: "mydata"
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        tmp_path = f.name

    try:
        config = load_config(tmp_path)
        config.buffer.flush_interval = 300
        config.filter.whitelist.append("333")
        save_config(config, tmp_path)

        reloaded = load_config(tmp_path)
        assert reloaded.buffer.flush_interval == 300
        assert "333" in reloaded.filter.whitelist
        assert reloaded.llm.model == "test-model"
    finally:
        os.unlink(tmp_path)
