import sys
import httpx

BASE = "http://127.0.0.1:8899"


def _status():
    r = httpx.get(f"{BASE}/status", timeout=5)
    data = r.json()
    print(f"\n连接: {'[已连接]' if data['connected'] else '[未连接]'}")
    print(f"Flush 间隔: {data['flush_interval']}s")
    print(f"待分析消息: {data['total_pending']} 条 ({data['pending_chats']} 个群)")
    if data["chats"]:
        print("\n群聊缓存:")
        for name, info in data["chats"].items():
            print(f"  [{info['id']}] {name}  [{info['pending']} 条待处理]")


def _list():
    r = httpx.get(f"{BASE}/list", timeout=5)
    items = r.json()
    if not items:
        print("暂无分析记录")
        return
    for item in items:
        print(f"\n[{item['name']}]")
        print(f"  {item['topic']}")


def _show(chat_id):
    r = httpx.get(f"{BASE}/show/{chat_id}", timeout=5)
    if r.status_code == 404:
        print(f"群 {chat_id} 暂无分析记录")
        return
    data = r.json()
    print(f"\n━━━ {data['name']} ━━━")
    print(f"\n话题: {data['topic_summary']}")
    print(f"情绪: {data['sentiment']}")
    if data["knowledge_cards"]:
        print("\n知识卡:")
        for card in data["knowledge_cards"]:
            print(f"  • {card}")
    if data["key_quotes"]:
        print("\n关键引用:")
        for q in data["key_quotes"]:
            print(f"  > {q}")


def _flush(chat_id):
    r = httpx.post(f"{BASE}/flush/{chat_id}", timeout=60)
    data = r.json()
    if data["status"] == "empty":
        print(data["message"])
        return
    for res in data["results"]:
        print(f"\n话题: {res['topic_summary']}")
        print(f"情绪: {res['sentiment']}")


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
            _show(sys.argv[2])
        elif cmd == "flush":
            _flush(sys.argv[2])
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
