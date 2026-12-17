from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx


class LiveTalkingClient:
    """Async adapter matching lipku/LiveTalking HTTP + WebRTC signaling endpoints."""

    def __init__(self) -> None:
        self.sessionid: int = 0
        self.connected: bool = False
        self.last_error: str = ""

    def set_session(self, sessionid: int) -> None:
        self.sessionid = int(sessionid)

    async def check_health(self, base_url: str) -> dict[str, Any]:
        url = base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.post(f"{url}/is_speaking", json={"sessionid": self.sessionid})
                if r.status_code < 500:
                    self.connected = True
                    self.last_error = ""
                    return {"ok": True, "url": url, "sessionid": self.sessionid, "status_code": r.status_code}
                self.connected = False
                self.last_error = f"HTTP {r.status_code}"
                return {"ok": False, "error": self.last_error}
        except Exception as e:
            self.connected = False
            self.last_error = str(e)
            return {"ok": False, "error": str(e)}

    async def proxy_offer(self, base_url: str, sdp: str, sdp_type: str = "offer") -> dict[str, Any]:
        url = base_url.rstrip("/")
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(f"{url}/offer", json={"sdp": sdp, "type": sdp_type})
            r.raise_for_status()
            data = r.json()
        if "sessionid" in data:
            self.sessionid = int(data["sessionid"])
        self.connected = True
        self.last_error = ""
        return data

    async def send_audio(self, base_url: str, wav_path: Path, sessionid: int | None = None) -> dict[str, Any]:
        """POST multipart/form-data to /humanaudio with fields 'file' and 'sessionid'."""
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        async with httpx.AsyncClient(timeout=20.0) as client:
            with wav_path.open("rb") as f:
                files = {"file": (wav_path.name, f, "audio/wav")}
                data = {"sessionid": str(sid)}
                r = await client.post(f"{url}/humanaudio", data=data, files=files)
                r.raise_for_status()
                self.connected = True
                try:
                    return r.json()
                except Exception:
                    return {"ok": True}

    async def send_text(
        self, base_url: str, text: str, interrupt: bool = False, sessionid: int | None = None
    ) -> dict[str, Any]:
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                f"{url}/human",
                json={"sessionid": sid, "type": "echo", "interrupt": interrupt, "text": text},
            )
            r.raise_for_status()
            self.connected = True
            return r.json()

    async def interrupt(self, base_url: str, sessionid: int | None = None) -> None:
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                await client.post(f"{url}/interrupt_talk", json={"sessionid": sid})
        except Exception:
            pass

    async def is_speaking(self, base_url: str, sessionid: int | None = None) -> bool:
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                r = await client.post(f"{url}/is_speaking", json={"sessionid": sid})
                if r.status_code == 200:
                    data = r.json()
                    return bool(data.get("data", False))
        except Exception:
            pass
        return False
