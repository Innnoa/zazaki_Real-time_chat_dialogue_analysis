# QQ 实时对话 AI 分析系统

通过 NapCatQQ WebSocket 实时接收 QQ 群聊/私聊消息，用大模型对聊天内容做结构化分析，产出四维度的信息卡片。

## 分析维度

| 维度 | 说明 |
|------|------|
| 知识 | 事实性内容：游戏机制、物品来源、公式规则、操作方法 |
| 情报 | 时效性信息：活动日期、价格档位、绝版提醒、联动预告 |
| 槽点 | 观点与情绪：不满、争议、吐槽、强烈态度 |
| 梗 | 圈内黑话：谐音梗、自嘲、社区文化符号 |

每条消息归入最匹配的类别，不重复、不强行归类。

## 前置要求

- Python 3.11+
- [NapCatQQ](https://github.com/NapNeko/NapCatQQ) 已安装并启用正向 WebSocket
- DeepSeek API Key（或其他 OpenAI 兼容 API）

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

### CLI 操作

另开终端操作正在运行的服务：

```bash
qq-analyzer status              # 查看各群消息缓存
qq-analyzer flush 8             # 立即分析群号 8
qq-analyzer flush 3             # 或按编号：分析列表第 3 个
qq-analyzer show 8              # 查看最新分析结果
qq-analyzer list                # 列出所有群
qq-analyzer config              # 查看当前配置
```

## 完整 CLI 命令

| 命令 | 说明 |
|------|------|
| `status` | 查看服务状态与各群消息缓存 |
| `flush <群号\|编号>` | 立即触发 AI 分析某群 |
| `show <群号\|编号>` | 查看某群的完整分析（知识/情报/槽点/梗） |
| `list` | 列出所有群的最新分析记录 |
| `learn <群号\|编号>` | 技术学习分析（面向技术群） |
| `learn-show <群号>` | 查看学习分析结果 |
| `config` | 查看当前配置 |

## 配置说明 (`config.yaml`)

```yaml
ws:
  url: "ws://localhost:3001"     # NapCatQQ WebSocket 地址
  access_token: ""               # 可选，access_token
  http_url: "http://localhost:3000"
  http_token: ""

buffer:
  flush_interval: 120            # 自动分析间隔（秒）

filter:
  whitelist: []                  # 监控群号白名单，空表示全部

llm:
  provider: "openai_compatible"
  base_url: "https://api.deepseek.com"
  api_key: "${DEEPSEEK_API_KEY}" # 支持 ${ENV_VAR} 引用
  model: "deepseek-chat"
  max_tokens: 2048
  temperature: 0.3

output:
  data_dir: "data"               # 分析结果输出目录

control:
  port: 8899                     # CLI 连接端口
```

## 输出

- **终端**：Rich 格式的分析结果，按四维度展示
- **Markdown**：`data/YYYY-MM-DD/{chat_id}.md`，每次分析追加写入
- **JSONL**：`data/YYYY-MM-DD/{chat_id}_raw.jsonl`，原始消息备份

## 架构

```
QQ 群消息 → NapCatQQ WS → buffer（缓冲）→ analyzer（调 LLM）→ output（输出/落盘）
                              ↑                        │
                          control_server ←── CLI ──────┘
```

- **消息持久化**：消息同时写入 SQLite (`data/messages.db`)，重启后自动恢复未分析的消息到缓冲队列
- **单批上限**：每次分析最多取 100 条消息，超出部分留在队列下次处理
- **JSON 容错**：LLM 返回非标准 JSON（如被 markdown 代码块包裹）时自动提取
- **解析失败保护**：解析失败时消息自动放回队列重试，同时原始返回内容留存可查
