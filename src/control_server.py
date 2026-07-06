import asyncio
import json
import logging
import time

from aiohttp import web

from src.models import AppConfig, AnalysisResult
from src.models import LearnResult
from src.models import SummaryContext
from src.buffer import MessageBuffer
from src.analyzer import Analyzer, MAX_BATCH_SIZE
from src.output import OutputWriter
from src.name_resolver import NameResolver
from src.store import MessageStore

logger = logging.getLogger(__name__)


class ControlServer:
    def __init__(
        self,
        config: AppConfig,
        buffer: MessageBuffer,
        analyzer: Analyzer,
        output_writer: OutputWriter,
        name_resolver: NameResolver,
        store: MessageStore | None = None,
    ):
        self._cfg = config
        self._buffer = buffer
        self._analyzer = analyzer
        self._output = output_writer
        self._name_resolver = name_resolver
        self._store = store
        self._results: dict[str, AnalysisResult] = {}
        self._learn_results: dict[str, LearnResult] = {}
        self._last_learn_at: dict[str, float] = {}
        self._last_flush: float = 0
        self._connected = False
        self._app = web.Application()
        self._setup_routes()

    @property
    def connected(self):
        return self._connected

    @connected.setter
    def connected(self, val):
        self._connected = val

    def store_result(self, chat_id: str, result: AnalysisResult, ts: float):
        self._results[chat_id] = result
        self._last_flush = ts

    def _setup_routes(self):
        self._app.router.add_get("/status", self._handle_status)
        self._app.router.add_get("/list", self._handle_list)
        self._app.router.add_get("/show/{chat_id}", self._handle_show)
        self._app.router.add_post("/flush_all", self._handle_flush_all)
        self._app.router.add_post("/flush/{chat_id}", self._handle_flush)
        self._app.router.add_get("/config", self._handle_config)
        self._app.router.add_post("/learn/{chat_id}", self._handle_learn_flush)
        self._app.router.add_get("/learn/{chat_id}", self._handle_learn_show)

    async def _handle_status(self, request):
        bstatus = self._buffer.status()
        chats = []
        for cid in sorted(bstatus, key=lambda x: int(x) if x.isdigit() else x):
            count = bstatus[cid]
            name = self._name_resolver.resolve("group", cid)
            chats.append({"id": cid, "name": name, "pending": count})
        return web.json_response({
            "connected": bool(bstatus),
            "flush_interval": self._cfg.buffer.flush_interval,
            "pending_chats": len(bstatus),
            "total_pending": sum(bstatus.values()),
            "chats": chats,
        })

    async def _handle_list(self, request):
        items = []
        sorted_items = sorted(self._results.items(), key=lambda x: int(x[0]) if x[0].isdigit() else x[0])
        for idx, (cid, result) in enumerate(sorted_items):
            name = self._name_resolver.resolve("group", cid)
            items.append({
                "index": idx + 1,
                "id": cid,
                "name": name,
                "topic": result.topic_summary[:80] if result.topic_summary else "",
                "sentiment": result.sentiment[:40] if result.sentiment else "",
            })
        return web.json_response(items)

    async def _handle_show(self, request):
        chat_id = request.match_info["chat_id"]
        result = self._results.get(chat_id)
        if not result:
            return web.json_response({"error": "no analysis for this group"}, status=404)
        name = self._name_resolver.resolve("group", chat_id)
        return web.json_response({
            "id": chat_id,
            "name": name,
            "topic_summary": result.topic_summary,
            "sentiment": result.sentiment,
            "knowledge": result.knowledge,
            "intel": result.intel,
            "hot_takes": result.hot_takes,
            "memes": result.memes,
            "key_quotes": result.key_quotes,
        })

    async def _handle_flush(self, request):
        chat_id = request.match_info["chat_id"]
        return web.json_response(await self._do_flush(chat_id))

    async def _handle_learn_flush(self, request):
        chat_id = request.match_info["chat_id"]
        batches = await self._buffer.flush_one("group", chat_id)
        if not batches:
            return web.json_response({"status": "empty", "message": f"no pending messages for {chat_id}"})

        context = self._store.get_context("group", chat_id, 200) if self._store else None
        prev = self._learn_results.get(chat_id)
        last_at = self._last_learn_at.get(chat_id, 0)
        if time.time() - last_at > 3600:
            prev = None
        results = []
        for (_ct, _cid), messages in batches.items():
            name = self._name_resolver.resolve("group", chat_id)
            result = await self._analyzer.analyze_learn(messages, chat_name=name, context=context, prev_learn=prev)
            if result:
                self._learn_results[chat_id] = result
                self._last_learn_at[chat_id] = time.time()
                results.append({
                    "topic": result.topic,
                    "concepts": result.concepts,
                    "code_snippets": result.code_snippets,
                    "tools": result.tools,
                    "insights": result.insights,
                    "references": result.references,
                })

        return web.json_response({"status": "ok", "results": results})

    async def _handle_learn_show(self, request):
        chat_id = request.match_info["chat_id"]
        result = self._learn_results.get(chat_id)
        if not result:
            return web.json_response({"error": "no learn result for this group"}, status=404)
        name = self._name_resolver.resolve("group", chat_id)
        return web.json_response({
            "id": chat_id,
            "name": name,
            "topic": result.topic,
            "concepts": result.concepts,
            "code_snippets": result.code_snippets,
            "tools": result.tools,
            "insights": result.insights,
            "references": result.references,
        })

    async def _do_flush(self, chat_id: str):
        if not self._store:
            return {"status": "empty", "message": "store not available"}

        try:
            all_messages = self._store.get_pending("group", chat_id, limit=5000)
        except Exception as e:
            logger.exception(f"分析 [{chat_id}]: 数据库查询待分析消息失败")
            return {"status": "error", "message": f"数据库查询失败: {e}"}

        if not all_messages:
            return {"status": "empty", "message": f"no pending messages for {chat_id}"}

        await self._buffer.flush_one("group", chat_id)

        total = len(all_messages)
        logger.info(f"分析 [{chat_id}]: {total} 条待分析消息, {max(1, (total + MAX_BATCH_SIZE - 1) // MAX_BATCH_SIZE)} 批次")

        results = []
        try:
            summary_ctx = self._store.get_summary_context("group", chat_id)
        except Exception:
            logger.exception(f"分析 [{chat_id}]: 获取累计摘要失败")
            summary_ctx = None
        name = self._name_resolver.resolve("group", chat_id)
        offset = 0

        while offset < total:
            batch = all_messages[offset:offset + MAX_BATCH_SIZE]
            offset += len(batch)
            batch_num = (offset + MAX_BATCH_SIZE - 1) // MAX_BATCH_SIZE

            try:
                context = self._store.get_context("group", chat_id, 100)
            except Exception:
                logger.exception(f"分析 [{chat_id}]: 获取上下文失败")
                context = None

            try:
                result = await self._analyzer.analyze(batch, chat_name=name, context=context, summary_ctx=summary_ctx)
            except Exception:
                logger.exception(f"分析 [{chat_id}] 第 {batch_num} 批: 分析器异常")
                self._buffer.put_back("group", chat_id, batch + all_messages[offset:])
                return {"status": "error", "message": "LLM 分析异常，消息已放回待处理队列"}

            if not result:
                logger.error(f"分析 [{chat_id}] 第 {batch_num} 批失败，放回 {len(batch) + (total - offset)} 条消息")
                self._buffer.put_back("group", chat_id, batch + all_messages[offset:])
                return {"status": "error", "message": "LLM API 调用失败，消息已放回待处理队列"}

            if result.topic_summary.startswith("(解析失败"):
                logger.warning(f"分析 [{chat_id}] 第 {batch_num} 批 LLM 返回非 JSON 数据，跳过")
                continue

            summary_ctx = SummaryContext(
                chat_type=result.chat_type,
                chat_id=result.chat_id,
                topic_summary=result.topic_summary,
                sentiment=result.sentiment,
                knowledge=(summary_ctx.knowledge[-20:] if summary_ctx else []) + result.knowledge,
                intel=(summary_ctx.intel[-20:] if summary_ctx else []) + result.intel,
                hot_takes=(summary_ctx.hot_takes[-20:] if summary_ctx else []) + result.hot_takes,
                memes=(summary_ctx.memes[-20:] if summary_ctx else []) + result.memes,
                updated_at=time.time(),
            )
            try:
                self._store.save_summary_context(summary_ctx)
            except Exception:
                logger.exception(f"分析 [{chat_id}] 第 {batch_num} 批: 保存累计摘要失败")

            self.store_result(chat_id, result, time.time())
            raw = [
                {"nickname": m.nickname, "text": m.text, "time": m.time}
                for m in batch
            ]
            try:
                self._output.write(result, raw)
            except Exception:
                logger.exception(f"分析 [{chat_id}] 第 {batch_num} 批: 写入输出文件失败")
            results.append({
                "topic_summary": result.topic_summary,
                "sentiment": result.sentiment,
                "knowledge": result.knowledge,
                "intel": result.intel,
                "hot_takes": result.hot_takes,
                "memes": result.memes,
                "key_quotes": result.key_quotes,
                "raw_output": result.raw_output,
            })

            if offset < total:
                await asyncio.sleep(1)

        try:
            self._store.mark_flushed("group", chat_id)
        except Exception:
            logger.exception(f"分析 [{chat_id}]: 标记已分析失败")

        logger.info(f"分析 [{chat_id}]: 完成, {total} 条消息 → {len(results)} 批结果")
        return {"status": "ok", "total": total, "batches": len(results), "results": results}

    async def _handle_flush_all(self, request):
        if not self._store:
            return web.json_response({"status": "error", "message": "store not available"})

        try:
            pending_chats = self._store.get_pending_chats()
        except Exception as e:
            logger.exception("批量分析: 获取待分析群列表失败")
            return web.json_response({"status": "error", "message": f"数据库查询失败: {e}"})

        if not pending_chats:
            return web.json_response({"status": "empty", "message": "no pending messages"})

        async def _flush_one_bg(chat_id: str):
            try:
                result = await self._do_flush(chat_id)
                status = result.get("status", "?")
                logger.info(f"后台批量分析 [{chat_id}]: {status}")
            except Exception as e:
                logger.exception(f"后台批量分析 [{chat_id}] 失败: {e}")

        for _ct, chat_id in pending_chats:
            asyncio.ensure_future(_flush_one_bg(chat_id))

        return web.json_response({
            "status": "started",
            "message": f"已为 {len(pending_chats)} 个群启动后台分析",
            "count": len(pending_chats),
        })

    async def _handle_config(self, request):
        return web.json_response({
            "ws_url": self._cfg.ws.url,
            "model": self._cfg.llm.model,
            "base_url": self._cfg.llm.base_url,
            "flush_interval": self._cfg.buffer.flush_interval,
            "whitelist": self._cfg.filter.whitelist,
            "data_dir": self._cfg.output.data_dir,
        })

    async def start(self, host: str = "127.0.0.1", port: int = 8899):
        runner = web.AppRunner(self._app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, host, port)
        await site.start()
        logger.info(f"控制服务已启动 {host}:{port}")
