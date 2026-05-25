# QQ 实时对话 AI 分析系统

## 前置要求

- Python 3.11+
- [NapCatQQ](https://github.com/NapNeko/NapCatQQ) 已安装并启用正向 WebSocket
- DeepSeek API Key（或其他 OpenAI 兼容 API）

## 快速开始

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml
export DEEPSEEK_API_KEY=sk-your-key
python run.py
```

## 配置说明

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| ws.url | ws://localhost:3001 | NapCatQQ 正向 WebSocket 地址 |
| buffer.flush_interval | 120 | 分析粒度（秒） |
| llm.model | deepseek-chat | 模型名 |
| llm.api_key | ${DEEPSEEK_API_KEY} | API 密钥，支持环境变量引用 |

## 输出

- 终端：格式化分析结果
- 文件：`data/YYYY-MM-DD/{chat_id}.md`（分析报告）+ `{chat_id}_raw.jsonl`（原始消息）
