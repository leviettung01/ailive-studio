from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import httpx


class TikTokConnector:
    """Connects to TikTok Live chat via optional TikTokLive library, or runs in simulator mode."""

    def __init__(self) -> None:
        self.mode: str = "simulator"
        self.username: str = ""
        self.connected: bool = False
        self.last_error: str = ""
        self._task: asyncio.Task[None] | None = None
        self._client: Any = None

    def status_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "username": self.username,
            "connected": self.connected,
            "last_error": self.last_error,
        }

    async def connect(
        self,
        username: str,
        mode: str,
        on_event: Callable[[dict[str, Any]], Awaitable[None]],
        eulerstream_api_key: str = "",
    ) -> dict[str, Any]:
        await self.disconnect()
        self.mode = mode
        self.username = username.strip().lstrip("@")
        self.last_error = ""

        if mode == "simulator":
            self.connected = True
            return self.status_dict()

        if not self.username:
            raise RuntimeError("Vui lòng nhập @username kênh TikTok đang live.")

        try:
            from TikTokLive import TikTokLiveClient
            from TikTokLive.events import CommentEvent, ConnectEvent, DisconnectEvent, GiftEvent, JoinEvent
        except ImportError as e:
            self.last_error = "Chưa cài thư viện TikTokLive."
            raise RuntimeError(
                "Chưa cài gói tùy chọn TikTokLive. Chạy lệnh: pip install -r backend/requirements-tiktok.txt"
            ) from e

        kwargs: dict[str, Any] = {}
        if eulerstream_api_key.strip():
            kwargs["web_defaults"] = {"sign_api_key": eulerstream_api_key.strip()}

        try:
            client = TikTokLiveClient(unique_id=f"@{self.username}", **kwargs)
        except TypeError:
            client = TikTokLiveClient(unique_id=f"@{self.username}")
        self._client = client

        @client.on(ConnectEvent)
        async def _on_connect(_: Any) -> None:
            self.connected = True
            self.last_error = ""

        @client.on(DisconnectEvent)
        async def _on_disconnect(_: Any) -> None:
            self.connected = False

        @client.on(CommentEvent)
        async def _on_comment(event: Any) -> None:
            nick = getattr(getattr(event, "user", None), "nickname", "") or "Khách"
            text = getattr(event, "comment", "") or ""
            await on_event({"event_type": "comment", "nickname": nick, "comment": text})

        @client.on(JoinEvent)
        async def _on_join(event: Any) -> None:
            nick = getattr(getattr(event, "user", None), "nickname", "") or "Khách"
            await on_event({"event_type": "join", "nickname": nick, "comment": ""})

        @client.on(GiftEvent)
        async def _on_gift(event: Any) -> None:
            nick = getattr(getattr(event, "user", None), "nickname", "") or "Khách"
            gname = getattr(getattr(event, "gift", None), "name", "quà") or "quà"
            gcount = int(getattr(event, "repeat_count", 1) or 1)
            if getattr(event, "streaking", False):
                return
            await on_event(
                {"event_type": "gift", "nickname": nick, "comment": "", "gift_name": gname, "gift_count": gcount}
            )

        async def _runner() -> None:
            try:
                await client.start()
            except asyncio.CancelledError:
                pass
            except Exception as e:
                self.connected = False
                self.last_error = str(e)

        self._task = asyncio.create_task(_runner())
        self.connected = True
        return self.status_dict()

    async def disconnect(self) -> None:
        self.connected = False
        if self._client:
            try:
                await self._client.disconnect()
            except Exception:
                pass
            self._client = None
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except BaseException:
                pass
            self._task = None


async def send_reply_webhook(url: str, payload: dict[str, Any]) -> bool:
    if not url or not url.strip():
        return False
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.post(url.strip(), json=payload)
            return r.status_code < 400
    except Exception:
        return False
