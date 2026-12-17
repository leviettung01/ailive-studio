from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import time


class LiveTalkingClient:
    """Async adapter matching lipku/LiveTalking HTTP + WebRTC signaling endpoints."""

    def __init__(self) -> None:
        self.sessionid: int = 0
        self.connected: bool = False
        self.last_error: str = ""

        self.lease_until = 0.0
        self.pending_sessions: dict[int, float] = {}
        self.api_key: str = ""
        self.current_audiotype: int = 0
        self.recording: bool = False

    def _headers(self) -> dict[str, str]:
        tok = (self.api_key or "").strip()
        return {"Authorization": f"Bearer {tok}"} if tok else {}

    @property
    def stage_ready(self) -> bool:
        return time.monotonic() < self.lease_until

    def claim(self, sid: int) -> bool:
        now = time.monotonic()
        if self.stage_ready and self.sessionid != sid:
            return False
        if self.pending_sessions.get(sid, 0) <= now:
            return False
        self.sessionid = sid
        self.lease_until = now + 9
        self.pending_sessions = {sid: now + 18}
        return True

    @staticmethod
    def checked(r: httpx.Response) -> dict:
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or data.get("code", 0) not in (0, "0", 200) or data.get("ok") is False:
            raise ValueError("LiveTalking từ chối yêu cầu")
        return data

    async def check_health(self, base_url: str) -> dict[str, Any]:
        url = base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3.0, headers=self._headers()) as client:
                r = await client.post(f"{url}/is_speaking", json={"sessionid": self.sessionid})
                if isinstance(self.checked(r).get("data"), bool):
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
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            r = await client.post(f"{url}/offer", json={"sdp": sdp, "type": sdp_type})
            r.raise_for_status()
            data = r.json()
        if "sessionid" in data:
            now = time.monotonic()
            self.pending_sessions = {k:v for k,v in self.pending_sessions.items() if v > now}
            self.pending_sessions[int(data["sessionid"])] = now + 30
        self.connected = True
        self.last_error = ""
        return data

    async def send_audio(self, base_url: str, wav_path: Path, sessionid: int | None = None) -> dict[str, Any]:
        """POST multipart/form-data to /humanaudio with fields 'file' and 'sessionid'."""
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        async with httpx.AsyncClient(timeout=20.0, headers=self._headers()) as client:
            with wav_path.open("rb") as f:
                files = {"file": (wav_path.name, f, "audio/wav")}
                data = {"sessionid": str(sid)}
                r = await client.post(f"{url}/humanaudio", data=data, files=files)
                r.raise_for_status()
                self.connected = True
                return self.checked(r)

    async def send_text(
        self, base_url: str, text: str, interrupt: bool = False, sessionid: int | None = None
    ) -> dict[str, Any]:
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            r = await client.post(
                f"{url}/human",
                json={"sessionid": sid, "type": "echo", "interrupt": interrupt, "text": text},
            )
            r.raise_for_status()
            self.connected = True
            return self.checked(r)

    async def interrupt(self, base_url: str, sessionid: int | None = None) -> None:
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        try:
            async with httpx.AsyncClient(timeout=4.0, headers=self._headers()) as client:
                await client.post(f"{url}/interrupt_talk", json={"sessionid": sid})
        except Exception:
            pass

    async def is_speaking(self, base_url: str, sessionid: int | None = None) -> bool | None:
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        try:
            async with httpx.AsyncClient(timeout=2.5, headers=self._headers()) as client:
                r = await client.post(f"{url}/is_speaking", json={"sessionid": sid})
                value = self.checked(r).get("data")
                return value if isinstance(value, bool) else None
        except Exception as exc:
            self.last_error = str(exc)
            return None

    async def set_audiotype(
        self, base_url: str, audiotype: int, reinit: bool = False, sessionid: int | None = None
    ) -> dict[str, Any]:
        """POST /set_audiotype to switch avatar idle/action video clip on LiveTalking."""
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        async with httpx.AsyncClient(timeout=8.0, headers=self._headers()) as client:
            r = await client.post(
                f"{url}/set_audiotype",
                json={"sessionid": sid, "audiotype": int(audiotype), "reinit": bool(reinit)},
            )
            data = self.checked(r)
        self.current_audiotype = int(audiotype)
        return data

    async def record(self, base_url: str, start: bool, sessionid: int | None = None) -> dict[str, Any]:
        """POST /record (start_record / end_record) to capture digital human video on LiveTalking server."""
        url = base_url.rstrip("/")
        sid = self.sessionid if sessionid is None else int(sessionid)
        rec_type = "start_record" if start else "end_record"
        async with httpx.AsyncClient(timeout=10.0, headers=self._headers()) as client:
            r = await client.post(f"{url}/record", json={"sessionid": sid, "type": rec_type})
            data = self.checked(r)
        self.recording = bool(start)
        return data
