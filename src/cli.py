import json
import sys
import time as _time
import httpx
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.text import Text

from src.colorizer import colorize

console = Console()
BASE = "http://127.0.0.1:8899"


def _resolve_chat_id(arg: str) -> str:
    if arg.isdigit():
        r = httpx.get(f"{BASE}/status", timeout=5)
        data = r.json()
        for i, chat in enumerate(data.get("chats", []), 1):
            if str(i) == arg:
                return chat["id"]
    return arg


def _status():
    r = httpx.get(f"{BASE}/status", timeout=5)
    data = r.json()
    console.print(f"\n连接: {'[#a6e3a1]已连接[/#a6e3a1]' if data['connected'] else '[#f38ba8]未连接[/#f38ba8]'}")
    console.print(f"Flush 间隔: {data['flush_interval']}s")
    console.print(f"待分析消息: {data['total_pending']} 条 ({data['pending_chats']} 个群)")
    if data["chats"]:
        console.print("\n[bold #f9e2af]群聊缓存:[/bold #f9e2af]")
        for i, chat in enumerate(data["chats"], 1):
            console.print(f"  [#6c7086]{i}.[/#6c7086] [{chat['id']}] {chat['name']}  [[#94e2d5]{chat['pending']}[/#94e2d5] 条待处理]")


def _list():
    r = httpx.get(f"{BASE}/list", timeout=5)
    items = r.json()
    if not items:
        console.print("[#6c7086]暂无分析记录[/#6c7086]")
        return
    for item in items:
        console.print(f"\n[bold #cba6f7]{item['index']}. [{item['name']}][/bold #cba6f7]")
        console.print(f"  {item['topic']}")


def _show(chat_id):
    r = httpx.get(f"{BASE}/show/{chat_id}", timeout=5)
    if r.status_code == 404:
        console.print(f"[#6c7086]群 {chat_id} 暂无分析记录[/#6c7086]")
        return
    data = r.json()
    console.print(f"\n[bold #cba6f7]━━━ {data['name']} ━━━[/bold #cba6f7]")
    console.print(f"\n[bold #f9e2af]话题[/bold #f9e2af]: {colorize(data['topic_summary'])}")
    console.print(f"[bold #f9e2af]情绪[/bold #f9e2af]: {colorize(data['sentiment'])}")
    for label, key in [("知识", "knowledge"), ("情报", "intel"), ("槽点", "hot_takes"), ("梗", "memes")]:
        if data.get(key):
            console.print(f"\n[bold #f9e2af]{label}[/bold #f9e2af]:")
            for i, card in enumerate(data[key], 1):
                console.print(f"  [#6c7086]{i}.[/#6c7086] {colorize(card)}")
    if data["key_quotes"]:
        console.print("\n[bold #f9e2af]关键引用[/bold #f9e2af]:")
        for i, q in enumerate(data["key_quotes"], 1):
            console.print(f"  [#6c7086 italic]{i}. {colorize(q)}[/#6c7086 italic]")


def _flush(chat_id):
    r = httpx.post(f"{BASE}/flush/{chat_id}", timeout=120)
    data = r.json()
    if data["status"] == "empty":
        console.print(f"[#6c7086]{data['message']}[/#6c7086]")
        return
    for res in data["results"]:
        console.print(f"\n[bold #f9e2af]话题[/bold #f9e2af]: {colorize(res['topic_summary'])}")
        console.print(f"[bold #f9e2af]情绪[/bold #f9e2af]: {colorize(res['sentiment'])}")
        if "解析失败" in res.get("topic_summary", "") and res.get("raw_output"):
            console.print(f"\n[bold #f38ba8]原始返回[/bold #f38ba8]:\n[#45475a]{res['raw_output']}[/#45475a]")
        for label, key in [("知识", "knowledge"), ("情报", "intel"), ("槽点", "hot_takes"), ("梗", "memes")]:
            if res.get(key):
                console.print(f"[bold #f9e2af]{label}[/bold #f9e2af]:")
                for i, card in enumerate(res[key], 1):
                    console.print(f"  [#6c7086]{i}.[/#6c7086] {colorize(card)}")
        if res.get("key_quotes"):
            console.print("[bold #f9e2af]关键引用[/bold #f9e2af]:")
            for i, q in enumerate(res["key_quotes"], 1):
                console.print(f"  [#6c7086 italic]{i}. {colorize(q)}[/#6c7086 italic]")


def _learn(chat_id):
    r = httpx.post(f"{BASE}/learn/{chat_id}", timeout=120)
    data = r.json()
    if data["status"] == "empty":
        console.print(f"[#6c7086]{data['message']}[/#6c7086]")
        return
    _print_learn(data["results"])


def _learn_show(chat_id):
    r = httpx.get(f"{BASE}/learn/{chat_id}", timeout=5)
    if r.status_code == 404:
        console.print(f"[#6c7086]群 {chat_id} 暂无学习分析[/#6c7086]")
        return
    _print_learn([r.json()])


def _print_learn(results: list[dict]):
    for res in results:
        console.print(f"\n[bold #cba6f7]═══ 技术学习分析 [{res.get('name', '')}] ═══[/bold #cba6f7]")
        if res.get("topic"):
            console.print(f"\n[bold #f9e2af]主题[/bold #f9e2af]: {colorize(res['topic'])}")
        if res.get("concepts"):
            console.print(f"\n[bold #89b4fa]概念与方法[/bold #89b4fa]:")
            for i, c in enumerate(res["concepts"], 1):
                console.print(f"  [#6c7086]{i}.[/#6c7086] {colorize(c)}")
        if res.get("code_snippets"):
            console.print(f"\n[bold #a6e3a1]代码 / 命令[/bold #a6e3a1]:")
            for i, s in enumerate(res["code_snippets"], 1):
                console.print(f"  [#6c7086]{i}.[/#6c7086] [#45475a]{s}[/#45475a]")
        if res.get("tools"):
            console.print(f"\n[bold #94e2d5]工具 / 资源[/bold #94e2d5]:")
            for i, t in enumerate(res["tools"], 1):
                console.print(f"  [#6c7086]{i}.[/#6c7086] {colorize(t)}")
        if res.get("insights"):
            console.print(f"\n[bold #fab387]经验与观点[/bold #fab387]:")
            for i, ins in enumerate(res["insights"], 1):
                console.print(f"  [#6c7086]{i}.[/#6c7086] {colorize(ins)}")
        if res.get("references"):
            console.print(f"\n[bold #d2a8ff]原话摘录[/bold #d2a8ff]:")
            for i, ref in enumerate(res["references"], 1):
                console.print(f"  [#6c7086 italic]{i}. {colorize(ref)}[/#6c7086 italic]")


def _watch():
    try:
        r = httpx.get(f"{BASE}/config", timeout=5)
        cfg = r.json()
    except httpx.ConnectError:
        console.print("[#f38ba8]错误: 无法连接到后台服务，请先启动 python run.py[/#f38ba8]")
        sys.exit(1)

    POLL_INTERVAL = 10
    FLUSH_THRESHOLD = 100
    console.print(f"[#a6e3a1]守护进程已启动[/#a6e3a1] | 阈值={FLUSH_THRESHOLD}条 | 轮询={POLL_INTERVAL}s | 按 Ctrl+C 停止\n")

    round_num = 0
    try:
        while True:
            round_num += 1
            timestamp = _time.strftime("%H:%M:%S")

            try:
                r = httpx.get(f"{BASE}/status", timeout=5)
                st = r.json()
            except Exception:
                console.print(f"[#6c7086][{timestamp}] 第 {round_num} 轮 | 状态查询失败，重试中...[/#6c7086]")
                _time.sleep(POLL_INTERVAL)
                continue

            total = st["total_pending"]

            if total == 0:
                console.print(f"[#6c7086][{timestamp}] 第 {round_num} 轮 | 无待分析消息[/#6c7086]")
            elif total < FLUSH_THRESHOLD:
                console.print(
                    f"[#6c7086][{timestamp}] 第 {round_num} 轮 | 待分析: {total} 条 "
                    f"({st['pending_chats']} 个群，阈值 {FLUSH_THRESHOLD})[/#6c7086]"
                )
            else:
                console.print(
                    f"[#f9e2af][{timestamp}] 第 {round_num} 轮 | 待分析: {total} 条 "
                    f"({st['pending_chats']} 个群)，已达阈值，触发分析...[/#f9e2af]"
                )
                try:
                    r = httpx.post(f"{BASE}/flush_all", timeout=30)
                    try:
                        data = r.json()
                    except json.JSONDecodeError as je:
                        console.print(f"  [#f38ba8]JSON 解析失败: {je}[/#f38ba8]")
                        console.print(f"  [#45475a]原始响应 (前 500 字符): {r.text[:500]}[/#45475a]")
                        console.print(f"  [#45475a]HTTP 状态码: {r.status_code}[/#45475a]")
                    else:
                        if data.get("status") == "started":
                            console.print(f"  [#a6e3a1]{data.get('message', '')}[/#a6e3a1]")
                        else:
                            console.print(f"  [#6c7086]{data.get('message', '')}[/#6c7086]")
                except httpx.ReadTimeout:
                    console.print(f"  [#f38ba8]请求超时[/#f38ba8]")
                except Exception as e:
                    console.print(f"  [#f38ba8]请求失败: {e}[/#f38ba8]")

            _time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        console.print(f"\n[#6c7086]守护进程已停止，共运行 {round_num} 轮[/#6c7086]")


def _config():
    r = httpx.get(f"{BASE}/config", timeout=5)
    data = r.json()
    console.print(f"\nWS URL:    {data['ws_url']}")
    console.print(f"Model:     {data['model']}")
    console.print(f"Base URL:  {data['base_url']}")
    console.print(f"间隔:      {data['flush_interval']}s")
    console.print(f"白名单:    {', '.join(data['whitelist']) or '(全部)'}")
    console.print(f"数据目录:  {data['data_dir']}")


def _usage():
    console.print("\n[bold]用法:[/bold] qq-analyzer <命令> [参数]\n")
    console.print("  [#cba6f7]status[/#cba6f7]          查看服务状态与各群消息缓存")
    console.print("  [#cba6f7]list[/#cba6f7]            列出所有群的最新分析记录")
    console.print("  [#cba6f7]show[/#cba6f7] <群号|编号>  查看某群的完整分析")
    console.print("  [#cba6f7]flush[/#cba6f7] <群号|编号> 立即触发 AI 分析某群")
    console.print("  [#cba6f7]watch[/#cba6f7]           启动后台定时自动分析守护进程")
    console.print("  [#cba6f7]learn[/#cba6f7] <群号|编号> 技术学习分析（读更多上下文）")
    console.print("  [#cba6f7]learn-show[/#cba6f7] <群号>  查看学习分析结果")
    console.print("  [#cba6f7]config[/#cba6f7]          查看当前配置\n")
    console.print("[#6c7086]支持 -h / --help / help 或直接回车查看帮助[/#6c7086]")


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        _usage()
        return

    cmd = sys.argv[1]
    try:
        if cmd == "status":
            _status()
        elif cmd == "list":
            _list()
        elif cmd == "show":
            _show(_resolve_chat_id(sys.argv[2]))
        elif cmd == "flush":
            _flush(_resolve_chat_id(sys.argv[2]))
        elif cmd == "watch":
            _watch()
        elif cmd == "learn":
            _learn(_resolve_chat_id(sys.argv[2]))
        elif cmd == "learn-show":
            _learn_show(_resolve_chat_id(sys.argv[2]))
        elif cmd == "config":
            _config()
        else:
            console.print(f"\n[#f38ba8]未知命令:[/#f38ba8] {cmd}")
            _usage()
            sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[#6c7086]已取消[/#6c7086]")
        sys.exit(0)
    except httpx.ReadTimeout:
        console.print("[#f38ba8]错误: 请求超时，LLM API 响应过慢[/#f38ba8]")
        sys.exit(1)
    except httpx.ConnectError:
        console.print("[#f38ba8]错误: 无法连接到后台服务，请先启动 python run.py[/#f38ba8]")
        sys.exit(1)
    except IndexError:
        console.print(f"[#f38ba8]错误: {cmd} 需要参数[/#f38ba8]")
        sys.exit(1)


if __name__ == "__main__":
    main()
