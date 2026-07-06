# QQ 实时对话 AI 分析系统

通过 NapCatQQ WebSocket 实时接收 QQ 群聊/私聊消息，用大模型对聊天内容做结构化分析，产出四维度的信息卡片。支持 CLI 实时交互查询，可选 Telegram 接入。

## 分析维度

| 维度 | 说明 |
|------|------|
| 知识 | 事实性内容——游戏机制、物品来源、公式规则、操作方法 |
| 情报 | 时效性信息——活动日期、价格档位、绝版提醒、联动预告 |
| 槽点 | 观点与情绪——不满、争议、吐槽、强烈态度 |
| 梗 | 圈内黑话——谐音梗、自嘲、社区文化符号 |

每条消息归入最匹配的类别，不重复、不强行归类。

## 前置要求

- Python 3.11+
- [NapCatQQ](https://github.com/NapNeko/NapCatQQ) 已安装并启用正向 WebSocket
- DeepSeek API Key 或其他 OpenAI 兼容 API

## 快速开始

### 一键安装

```bash
git clone <repo-url>
cd Real-time_chat_dialogue_analysis
./install.sh
# 编辑 config.yaml 填入 API Key
export DEEPSEEK_API_KEY=sk-your-key
```

安装脚本会自动创建虚拟环境、安装依赖、生成配置文件，并将 `qq-analyzer` 安装到 `~/.local/bin/` 使其全局可用。

### 手动安装

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
```

### 启动后台服务

```bash
python run.py
# 如未激活 venv，用 ./venv/bin/python run.py
```

### CLI 操作（另开终端）

```bash
qq-analyzer status              # 查看各群消息缓存
qq-analyzer flush 8             # 立即分析群号 8
qq-analyzer flush 3             # 按列表编号触发分析
qq-analyzer watch               # 启动后台定时分析守护进程
qq-analyzer show 8              # 查看最新分析结果
qq-analyzer list                # 列出所有群
qq-analyzer config              # 查看当前配置
```

## 完整 CLI 命令

| 命令 | 说明 |
|------|------|
| `status` | 查看服务状态与各群消息缓存数 |
| `flush <群号\|编号>` | 立即触发 AI 分析指定群 |
| `watch` | 启动后台定时自动分析守护进程（按 `flush_interval` 周期轮询） |
| `show <群号\|编号>` | 查看某群的完整四维度分析 |
| `list` | 列出所有群的最新分析记录 |
| `learn <群号\|编号>` | 技术学习分析（面向技术群） |
| `learn-show <群号>` | 查看学习分析结果 |
| `config` | 查看当前运行配置 |

## 自动分析

系统支持两种自动分析模式：

1. **服务内置模式**：`python run.py` 启动后自带 `auto_flush` 后台任务，按 `buffer.flush_interval` 周期自动分析所有有消息的群。
2. **独立守护进程**：`qq-analyzer watch` 作为单独的终端命令运行，通过 HTTP 调用控制服务器驱动定时分析，可随时 Ctrl+C 停止而不影响消息采集。

两种模式都会将待分析消息全部处理完（分批循环），不再只取前 100 条。分析结果通过**累计摘要**（`summary_context`）在 SQLite 中持久化，每轮分析自动带入上轮的知识/情报/槽点/梗积累，避免重复提取。

## 配置说明

```yaml
# config.yaml

ws:
  url: "ws://localhost:3001"      # NapCatQQ WebSocket 地址
  access_token: ""                # 可选，ws 认证令牌
  http_url: "http://localhost:3000"
  http_token: ""

buffer:
  flush_interval: 120             # 自动分析间隔（秒）

filter:
  whitelist: []                   # 监控群号白名单，空 = 全部

llm:
  provider: "openai_compatible"
  base_url: "https://api.deepseek.com"
  api_key: "${DEEPSEEK_API_KEY}"  # 支持 ${ENV_VAR} 环境变量引用
  model: "deepseek-chat"
  max_tokens: 4096
  temperature: 0.3

output:
  data_dir: "data"                # 分析结果输出目录

control:
  port: 8899                      # CLI 控制服务器端口

# Telegram 接入（可选，去 https://my.telegram.org 申请 api_id/api_hash）
tg:
  enabled: false
  api_id: 123456
  api_hash: "your_hash"
  phone: "+86你的手机号"
```

## 架构

```
QQ 群消息 → NapCatQQ WS → store（SQLite 持久化）→ analyzer（调 LLM + 累计摘要）→ output（输出/落盘）
                │            ↑                        │                    │
                └── buffer ──┘                    control_server ←── CLI ──┘
                     (内存缓存)                   ↑                      │
                                           auto_flush 定时任务 ──────────┘
```


### 核心模块

| 模块 | 文件 | 职责 |
|------|------|------|
| 入口 | `run.py` → `src/main.py` | 组装组件、启动控制服务器、WebSocket 监听、auto_flush 定时任务、优雅关闭 |
| WS 监听 | `src/ws_listener.py` | 连接 NapCatQQ 正向 WS，解析 OneBot 格式消息，白名单过滤、指数退避重连 |
| 消息缓冲 | `src/buffer.py` | 内存中按 `(chat_type, chat_id)` 分组，辅助缓存，分析以 store 为信源 |
| 分析器 | `src/analyzer.py` | AsyncOpenAI 调用 LLM，JSON 容错提取、单批最多 100 条、累计摘要上下文注入 |
| 输出 | `src/output.py` | Rich 终端输出 + Markdown 落盘 + JSONL 原始备份 |
| SQLite 存储 | `src/store.py` | 消息持久化、已分析/未分析状态跟踪、重启队列恢复、累计摘要存取 |
| 控制服务器 | `src/control_server.py` | aiohttp HTTP 服务（端口 8899），暴露状态查询、手动/全量分析接口 |
| CLI 客户端 | `src/cli.py` | 通过 HTTP 调用控制服务器的 Rich 命令行工具，含 `watch` 守护模式 |
| 名称解析 | `src/name_resolver.py` | 通过 NapCat HTTP API 获取群名，带缓存 |
| 颜色方案 | `src/colorizer.py` | 基于 MD5 的 @昵称 确定性颜色 |
| Telegram | `src/tg_listener.py` | 可选 Telethon 客户端接入 Telegram 消息 |

### 设计要点

- **消息持久化**：消息同时写入 SQLite (`data/messages.db`)，分析以 store 为唯一信源，重启后自动恢复未分析的消息
- **全部处理**：每次分析循环处理所有待分析消息（分批，每批最多 100 条），不再只取第一批
- **累计摘要**：每轮分析结果的知识/情报/槽点/梗存入 `summary_context` 表，下轮自动注入 LLM prompt，避免重复提取、保持上下文连续性
- **JSON 容错**：LLM 返回非标准 JSON（markdown 代码块包裹等）时自动提取
- **解析失败保护**：解析失败时消息放回队列重试，原始返回内容留存可查
- **双重自动分析**：服务内置 `auto_flush` + CLI 独立 `watch` 守护进程，可灵活启停

## 项目结构

```
├── bin/qq-analyzer          # CLI 全局命令包装脚本
├── src/
│   ├── main.py              # 应用入口，组件组装与生命周期管理
│   ├── config.py            # YAML 配置加载，${ENV_VAR} 扩展
│   ├── models.py            # dataclass: Message, AnalysisResult, AppConfig 等
│   ├── ws_listener.py       # NapCatQQ WebSocket 消息监听
│   ├── tg_listener.py       # Telegram 消息监听（可选）
│   ├── buffer.py            # 内存消息缓冲队列
│   ├── analyzer.py          # LLM 分析引擎
│   ├── output.py            # 结果输出（终端/Markdown/JSONL）
│   ├── store.py             # SQLite 消息持久化
│   ├── control_server.py    # CLI 控制 HTTP 服务
│   ├── cli.py               # CLI 客户端
│   ├── name_resolver.py     # 群名解析
│   └── colorizer.py         # @昵称 颜色方案
├── tests/
│   ├── test_analyzer.py     # 分析器单元测试
│   ├── test_buffer.py       # 缓冲队列测试
│   ├── test_config.py       # 配置加载测试
│   └── test_output.py       # 输出格式测试
├── run.py                   # 启动脚本
├── install.sh               # 一键安装脚本
├── config.example.yaml      # 配置模板
├── requirements.txt         # Python 依赖
└── README.md
```

## 输出

- **终端**：Rich 格式的彩色分析结果，四维度分区展示
- **Markdown**：`data/YYYY-MM-DD/{chat_id}.md`，每次分析追加写入
- **JSONL**：`data/YYYY-MM-DD/{chat_id}_raw.jsonl`，原始消息完整备份
- **累计摘要**：`data/messages.db` → `summary_context` 表，持久化跨轮知识积累

## 使用场景示例

```bash
# 启动主服务（采集消息 + 自动分析）
python run.py

# 另开终端，实时查看状态
qq-analyzer status

# 启动独立定时分析守护进程（可在任意时刻启停）
qq-analyzer watch

# 手动触发某群分析
qq-analyzer flush 1103557103

# 查看分析结果
qq-analyzer show 1103557103
```

## 测试

```bash
source venv/bin/activate
pytest tests/ -v
```

当前覆盖 `analyzer`、`buffer`、`config`、`output` 核心模块的单元测试。

## 依赖

| 包 | 用途 |
|------|------|
| `websockets` | NapCatQQ WebSocket 客户端 |
| `httpx` | CLI HTTP 客户端、名称解析 HTTP 请求 |
| `openai` | LLM API 调用（AsyncOpenAI） |
| `rich` | 终端富文本渲染 |
| `PyYAML` | YAML 配置解析 |
| `aiohttp` | 控制服务器 HTTP |
| `telethon` | 可选 Telegram 消息监听 |
