import logging
import httpx

logger = logging.getLogger(__name__)


class NameResolver:
    def __init__(self, http_url: str, access_token: str = ""):
        self._http_url = http_url.rstrip("/")
        self._token = access_token
        self._cache: dict[str, str] = {}

    async def get_group_name(self, group_id: str) -> str:
        if group_id in self._cache:
            return self._cache[group_id]

        try:
            async with httpx.AsyncClient(timeout=5) as client:
                headers = {}
                if self._token:
                    headers["Authorization"] = f"Bearer {self._token}"
                resp = await client.post(
                    f"{self._http_url}/get_group_info",
                    json={"group_id": int(group_id)},
                    headers=headers,
                )
                data = resp.json()
                if data.get("status") == "ok":
                    name = data["data"]["group_name"]
                    self._cache[group_id] = name
                    return name
        except Exception as e:
            logger.debug(f"Failed to fetch group name for {group_id}: {e}")

        self._cache[group_id] = group_id
        return group_id

    def resolve(self, chat_type: str, chat_id: str) -> str:
        if chat_type == "private":
            return "私聊"
        return self._cache.get(chat_id, chat_id)

    def set_name(self, chat_id: str, name: str):
        self._cache[chat_id] = name
