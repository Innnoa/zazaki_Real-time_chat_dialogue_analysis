import sys
import httpx
from rich.console import Console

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
    console.print(f"\n连接: {'[green]已连接[/green]' if data['connected'] else '[red]未连接[/red]'}")
    console.print(f"Flush 间隔: {data['flush_interval']}s")
    console.print(f"待分析消息: {data['total_pending']} 条 ({data['pending_chats']} 个群)")
    if data["chats"]:
        console.print("\n[bold]群聊缓存:[/bold]")
        for i, chat in enumerate(data["chats"], 1):
            console.print(f"  [dim]{i}.[/dim] [{chat['id']}] {chat['name']}  [[cyan]{chat['pending']}[/cyan] 条待处理]")


def _list():
    r = httpx.get(f"{BASE}/list", timeout=5)
    items = r.json()
    if not items:
        console.print("[dim]暂无分析记录[/dim]")
        return
    for item in items:
        console.print(f"\n[bold cyan]{item['index']}. [{item['name']}][/bold cyan]")
        console.print(f"  {item['topic']}")


def _show(chat_id):
    r = httpx.get(f"{BASE}/show/{chat_id}", timeout=5)
    if r.status_code == 404:
        console.print(f"[dim]群 {chat_id} 暂无分析记录[/dim]")
        return
    data = r.json()
    console.print(f"\n[bold cyan]━━━ {data['name']} ━━━[/bold cyan]")
    console.print(f"\n[bold yellow]话题[/bold yellow]: {colorize(data['topic_summary'])}")
    console.print(f"[bold yellow]情绪[/bold yellow]: {colorize(data['sentiment'])}")
    if data["knowledge_cards"]:
        console.print("\n[bold yellow]知识卡[/bold yellow]:")
        for i, card in enumerate(data["knowledge_cards"], 1):
            console.print(f"  [dim]{i}.[/dim] {colorize(card)}")
    if data["key_quotes"]:
        console.print("\n[bold yellow]关键引用[/bold yellow]:")
        for i, q in enumerate(data["key_quotes"], 1):
            console.print(f"  [dim italic]{i}. {colorize(q)}[/dim italic]")


def _flush(chat_id):
    r = httpx.post(f"{BASE}/flush/{chat_id}", timeout=60)
    data = r.json()
    if data["status"] == "empty":
        console.print(f"[dim]{data['message']}[/dim]")
        return
    for res in data["results"]:
        console.print(f"\n[bold yellow]话题[/bold yellow]: {colorize(res['topic_summary'])}")
        console.print(f"[bold yellow]情绪[/bold yellow]: {colorize(res['sentiment'])}")
        if res.get("knowledge_cards"):
            console.print("[bold yellow]知识卡[/bold yellow]:")
            for i, card in enumerate(res["knowledge_cards"], 1):
                console.print(f"  [dim]{i}.[/dim] {colorize(card)}")
        if res.get("key_quotes"):
            console.print("[bold yellow]关键引用[/bold yellow]:")
            for i, q in enumerate(res["key_quotes"], 1):
                console.print(f"  [dim italic]{i}. {colorize(q)}[/dim italic]")


def _config():
    r = httpx.get(f"{BASE}/config", timeout=5)
    data = r.json()
    print(f"\nWS URL:    {data['ws_url']}")
    print(f"Model:     {data['model']}")
    print(f"Base URL:  {data['base_url']}")
    print(f"间隔:      {data['flush_interval']}s")
    print(f"白名单:    {', '.join(data['whitelist']) or '(全部)'}")
    print(f"数据目录:  {data['data_dir']}")


def main():
    if len(sys.argv) < 2:
        print("用法: qq-analyzer <命令> [参数]")
        print("  status          查看状态")
        print("  list            列出所有群分析记录")
        print("  show <群号>     查看某群最新分析")
        print("  flush <群号>    立即分析某群")
        print("  config          查看当前配置")
        sys.exit(1)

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
        elif cmd == "config":
            _config()
        else:
            print(f"未知命令: {cmd}")
            sys.exit(1)
    except httpx.ConnectError:
        print("错误: 无法连接到后台服务，请先启动 python run.py")
        sys.exit(1)
    except IndexError:
        print(f"错误: {cmd} 需要参数")
        sys.exit(1)


if __name__ == "__main__":
    main()
