# TUI 看板 — 设计文档

## 目标

为 QQ 实时对话 AI 分析系统添加 Textual TUI 看板，替代纯终端输出，提供：
- 按群组分类的分析结果浏览
- 点击切换群组查看历史分析
- 运行时动态调整设置（白名单、间隔、模型、输出模板）
- 设置变更实时生效、可选持久化

## 不做什么

- 不做历史回溯（只看运行后产生的分析）
- 不做图表/数据统计可视化
- 不做多标签页

---

## UI 布局

### 主界面

```
┌──── Header ───────────────────────────────────┐
│ QQ Chat Analyzer  v1.0    [Q]退出 [S]设置      │
├──── LeftPane ───┬──── AnalysisPane ────────────┤
│ ● 群名A (ID)    │  ━━━ 群名A | 16:50 ━━━        │
│   最近2分钟 +5   │  话题摘要: ...                  │
│                 │  情绪: ...                     │
│ ● 群名B (ID)    │  知识卡:                        │
│   空闲          │    • ...                       │
│                 │  关键引用:                       │
│  ─────────────  │    > ...                       │
│  底部操作栏      │                                │
│  [A]添加群 [R]  │                                │
│  移除群 [F]分析 │                                │
└─────────────────┴────────────────────────────────┘
```

#### Header
- 程序名 + 版本
- `[Q]` 退出短键提示
- `[S]` 设置短键提示

#### LeftPane — 群聊列表（约 20% 宽度）
- 每个群聊是一个 `ListItem`，显示群名/ID + 消息活跃状态
- 活跃状态：`+N 条`（buffer 内有 N 条待处理消息）或 `空闲`
- 点击或方向键选中，右侧切换对应分析面板
- 底部按钮栏：`[A]添加群` — 弹出对话框输入群号加入白名单；`[R]移除群` — 移除当前选中群；`[F]立即分析` — 强制 flush 当前群

#### AnalysisPane — 分析面板（约 80% 宽度）
- 显示选中群聊最新一次分析结果
- 渲染内容：话题摘要、情绪、知识卡（列表）、关键引用（引用块）
- 支持滚动（Textual `VerticalScroll`）
- 未选中时显示引导文字"← 选择群聊查看分析"

### 设置弹窗（Modal）

按 `S` 键弹出 Modal Screen，内容：

| 配置项 | 控件 | 说明 |
|--------|------|------|
| Flush 间隔 | Input (数字) | 单位秒，修改后立即生效 |
| Model | Input | 模型名称 |
| API Base URL | Input | API 地址 |
| API Key | Input (password) | 输入时显示 `****` |
| 白名单 | ListView | 显示当前群号列表 |
| 添加群号 | Input + 按钮 | 输入群号加入白名单 |

底部两个按钮：
- **保存到 config.yaml** — 持久化到文件
- **仅运行时生效** — 不写文件，关程序即失

白名单保存时同步更新 `config.yaml`，并即刻通知 ws_listener 更新过滤规则。

---

## 技术方案

### 框架

- Python 3.11+
- Textual >= 0.80.0（基于 Rich，CSS 布局，asyncio 原生）

### 组件映射

| 组件 | 当前实现 | TUI 后变化 |
|------|----------|-----------|
| ws_listener | 直接推入 buffer | 不变，仍推入 buffer |
| buffer | 定时 flush | flush 时机由 Textual `set_interval` 控制 |
| analyzer | 同步调用 API | 改为 Textual `Worker`，结果发 `post_message` |
| output | 终端 print + 文件 | 文件输出保留；终端输出改为 TUI 渲染 |
| 配置 | 文件加载一次 | 文件加载 + 运行时可变，提供 `update_config` 方法 |

### 数据流

```
ws_listener → Buffer
                  │
    ┌─────────────┼──────────────┐
    ▼             ▼               ▼
  [定时 flush]  [手动 flush]    [群状态更新]
    │             │               │
    ▼             ▼               │ 更新左侧栏小圆点/计数
  Analyzer.analyze()             │
    │                            │
    ▼                            │
  post_message(analysis_result) ─┤
    │                            │
    ▼                            ▼
  AnalysisPane.render()      群列表刷新
    │
    ▼
  OutputWriter.write()  # 文件落盘
```

### 设置变更实时生效

设置弹窗修改值后分为两类生效路径：

1. **只需改变量的**（间隔、模型名）— 直接写内存对象，下次 flush 生效
2. **需重建连接的**（base_url、api_key）— 重建 Analyzer 实例
3. **需通知外部模块的**（白名单）— 更新 `config.filter.whitelist`，ws_listener 每次检查

### 错误处理

| 场景 | 策略 |
|------|------|
| WebSocket 断连 | 左上角显示断连状态，自动重连 |
| API 调用失败 | 分析面板显示错误信息（红色），不崩溃 |
| 配置文件写入失败 | 弹窗提示权限错误 |
| 无效群号输入 | 弹窗提示格式错误 |

---

## 文件结构变化

```
qq-chat-analyzer/
├── src/
│   ├── main.py           # 新增 Textual App 入口
│   ├── tui/
│   │   ├── __init__.py
│   │   ├── app.py         # QQChatAnalyzer 主 App
│   │   ├── sidebar.py     # 左侧群聊列表
│   │   ├── analysis.py    # 右侧分析面板
│   │   ├── settings.py    # 设置弹窗
│   │   └── theme.tcss     # Textual CSS 样式
│   ├── ws_listener.py    # 保持不变
│   ├── buffer.py          # 新增状态查询方法
│   ├── analyzer.py        # 保持不变
│   └── output.py          # 格式函数复用
├── config.yaml            # 运行时可被覆写
├── requirements.txt       # 新增 textual
└── run.py                 # 不变
```

---

## 键盘快捷键

| 键 | 作用 |
|----|------|
| `↑↓` 或 `j/k` | 群列表上下切换 |
| `Enter` | 选中群聊，查看分析 |
| `S` | 打开设置弹窗 |
| `A` | 添加群号到白名单 |
| `R` | 移除当前群 |
| `F` | 强制分析当前群 |
| `Q` 或 `Ctrl+C` | 退出程序 |
