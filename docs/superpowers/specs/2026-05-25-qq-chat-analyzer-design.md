# QQ 实时对话 AI 分析系统 — 设计文档

## 目标

在个人电脑上实时接收 QQ 消息，以 2 分钟为时间窗口批量送入云端 AI，完成知识提取与对话理解，结果在终端实时输出并落盘保存。

## 不做什么

- 不做消息自动回复或干预
- 不做 Web UI
- 不使用本地模型

---

## 架构

```
QQ NT 客户端 → NapCatQQ (OneBot 11) → WebSocket (正向 ws)
                  │
                  ▼
         ┌─────────────────┐
         │   ws_listener    │  接收消息、解析 OneBot 协议
         └────────┬────────┘
                  ▼
         ┌─────────────────┐
         │     buffer       │  按 (chat_type, chat_id) 分组缓存
         │                  │  2 分钟定时器触发 flush
         └────────┬────────┘
                  ▼
         ┌─────────────────┐
         │    analyzer      │  构造 prompt，调 cloud LLM API
         └────────┬────────┘
                  ▼
         ┌─────────────────┐
         │     output       │  rich 终端输出 + 写本地文件
         └─────────────────┘
```

---

## 组件详述

### 1. ws_listener

- 连接 NapCatQQ 正向 WebSocket（默认 `ws://localhost:3001`）
- 解析 OneBot 11 事件：`message.private`（私聊）和 `message.group`（群聊）
- 提取字段：`message_id`, `user_id`, `nickname`, `group_id`（群聊时）, `message`（原始文本）, `time`
- 过滤掉非文本消息（图片、语音等的 description fallback 可后续扩展）
- 将解析后的消息丢入 buffer

### 2. buffer

- 内存数据结构：`dict[(chat_type, chat_id), list[Message]]`
- 启动一个后台 asyncio timer，每 120 秒执行一次 flush
- flush 时：对每个非空 buffer，将消息列表传入 analyzer
- flush 后清空该 buffer
- 线程安全通过 asyncio 单线程事件循环保证

### 3. analyzer

- 输入：一组来自同一对话的消息列表，格式为 `[{"nickname": ..., "text": ..., "time": ...}, ...]`
- 调用云端 LLM API（默认 DeepSeek Chat，通过 base_url 可切换 OpenAI 等）
- 系统 prompt 定义分析维度：
  - **话题摘要**（1-2 句当前讨论的主要话题）
  - **情绪走势**（各参与者的情绪倾向，如有变化标注）
  - **知识卡**（事实、观点、链接、决策、待办事项）
  - **关键引用**（值得保留的原话摘录）
- 输出结构化 JSON，供 output 模块消费
- 超时 30s，失败时记录错误并跳过本批次

### 4. output

- 终端输出：使用 `rich` 库，按分析维度分区渲染，支持颜色和面板
- 文件输出：同一对话的所有批次追加写入 `data/YYYY-MM-DD/{chat_id}.md`，按时间线组织
- 原始消息同时写入 `data/YYYY-MM-DD/{chat_id}_raw.jsonl`，便于后续重新分析

---

## 配置

通过 `config.yaml` 管理：

```yaml
ws:
  url: "ws://localhost:3001"

buffer:
  flush_interval: 120  # seconds

llm:
  provider: "openai_compatible"
  base_url: "https://api.deepseek.com"
  api_key: "${DEEPSEEK_API_KEY}"
  model: "deepseek-chat"
  max_tokens: 2048
  temperature: 0.3

output:
  data_dir: "data"
```

`api_key` 支持 `${ENV_VAR}` 环境变量引用，不硬编码密钥。

---

## 文件结构

```
qq-chat-analyzer/
├── src/
│   ├── __init__.py
│   ├── main.py           # 入口，启动 ws + buffer timer
│   ├── ws_listener.py    # WebSocket 连接与消息解析
│   ├── buffer.py         # 消息缓冲与定时 flush
│   ├── analyzer.py       # LLM 调用与分析结果解析
│   ├── output.py         # 终端输出 + 文件写入
│   └── config.py         # 配置加载
├── config.yaml           # 用户配置
├── config.example.yaml   # 配置模板（不含密钥）
├── requirements.txt
├── README.md
└── data/                 # 运行时生成，.gitignore
```

---

## 错误处理

| 场景 | 策略 |
|------|------|
| WebSocket 断连 | 自动重连，指数退避（1s/2s/4s/... 上限 60s） |
| API 调用失败 | 记录日志，跳过一次；连续 3 次失败报警 |
| API 返回非 JSON | 记录原始响应，跳过 |
| buffer flush 时某组消息为空 | 跳过 |
| config 加载失败 | 打印错误退出 |

---

## API 费用估算

假设每天活跃聊天 8 小时，平均每 2 分钟产生一批消息：
- 每天约 240 次 API 调用
- 每次 prompt ~500 tokens + 输出 ~500 tokens = ~1000 tokens
- 日均 ~240k tokens
- DeepSeek 当前定价：输入 0.27 元/百万 tokens，输出 1.1 元/百万 tokens，合计约 0.17 元/天

---

## 后续可扩展

- 对话状态持久化（SQLite）支持重启后恢复上下文
- 支持知识卡检索/搜索
- 多次分析交叉引用（跨批次关联）
- 用户自定义过滤规则（忽略某群/某人）
- 多平台接入（Telegram、微信）
