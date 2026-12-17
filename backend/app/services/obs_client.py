from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import uuid
from typing import Any

import websockets


class ObsWebSocketClient:
    """Pure-Python async OBS Studio WebSocket v5 client (built into OBS 28+)."""

    def __init__(self) -> None:
        self._ws: Any = None
        self._recv_task: asyncio.Task[None] | None = None
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self.connected: bool = False
        self.host: str = "127.0.0.1"
        self.port: int = 4455
        self.obs_version: str = ""
        self.last_error: str = ""

    def status_dict(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "host": self.host,
            "port": self.port,
            "obs_version": self.obs_version,
            "last_error": self.last_error,
        }

    async def connect(self, host: str, port: int, password: str = "") -> dict[str, Any]:
        await self.disconnect()
        self.host = host
        self.port = int(port)
        uri = f"ws://{host}:{port}"
        try:
            self._ws = await asyncio.wait_for(websockets.connect(uri, max_size=4 * 1024 * 1024), timeout=5.0)
            hello_raw = await asyncio.wait_for(self._ws.recv(), timeout=5.0)
            hello = json.loads(hello_raw)
            if hello.get("op") != 0:
                raise RuntimeError("Phản hồi OBS không đúng chuẩn WebSocket v5.")
            d = hello.get("d", {})
            self.obs_version = str(d.get("obsStudioVersion") or "")
            identify_d: dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 0}
            auth = d.get("authentication")
            if auth:
                if not password:
                    raise RuntimeError("OBS WebSocket đang bật mật khẩu — vui lòng nhập mật khẩu.")
                secret = base64.b64encode(
                    hashlib.sha256((password + auth["salt"]).encode("utf-8")).digest()
                ).decode("utf-8")
                auth_str = base64.b64encode(
                    hashlib.sha256((secret + auth["challenge"]).encode("utf-8")).digest()
                ).decode("utf-8")
                identify_d["authentication"] = auth_str
            await self._ws.send(json.dumps({"op": 1, "d": identify_d}))
            ident_raw = await asyncio.wait_for(self._ws.recv(), timeout=5.0)
            ident = json.loads(ident_raw)
            if ident.get("op") != 2:
                raise RuntimeError("Xác thực OBS WebSocket thất bại (kiểm tra lại mật khẩu).")
            self.connected = True
            self.last_error = ""
            self._recv_task = asyncio.create_task(self._recv_loop())
            return self.status_dict()
        except Exception as e:
            await self.disconnect()
            self.last_error = str(e)
            raise RuntimeError(f"Không kết nối được OBS ({uri}): {e}") from e

    async def disconnect(self) -> None:
        self.connected = False
        if self._recv_task:
            self._recv_task.cancel()
            try:
                await self._recv_task
            except BaseException:
                pass
            self._recv_task = None
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(RuntimeError("OBS đã ngắt kết nối."))
        self._pending.clear()

    async def _recv_loop(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                if msg.get("op") == 7:
                    d = msg.get("d", {})
                    rid = d.get("requestId")
                    fut = self._pending.pop(rid, None)
                    if fut and not fut.done():
                        fut.set_result(d)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self.last_error = str(e)
        finally:
            self.connected = False

    async def call(self, request_type: str, request_data: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.connected or not self._ws:
            raise RuntimeError("Chưa kết nối OBS Studio.")
        rid = uuid.uuid4().hex
        fut: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        payload: dict[str, Any] = {"op": 6, "d": {"requestType": request_type, "requestId": rid}}
        if request_data:
            payload["d"]["requestData"] = request_data
        await self._ws.send(json.dumps(payload))
        res = await asyncio.wait_for(fut, timeout=6.0)
        status = res.get("requestStatus", {})
        if not status.get("result"):
            raise RuntimeError(f"OBS {request_type} lỗi: {status.get('comment') or status.get('code')}")
        return res.get("responseData") or {}

    async def get_overview(self) -> dict[str, Any]:
        if not self.connected:
            return {"connected": False, "scenes": [], "current_scene": "", "items": [], "stats": {}}
        scenes_data = await self.call("GetSceneList")
        current = scenes_data.get("currentProgramSceneName", "")
        scenes = [s["sceneName"] for s in reversed(scenes_data.get("scenes", []))]
        items = []
        if current:
            it_data = await self.call("GetSceneItemList", {"sceneName": current})
            items = [
                {
                    "id": i["sceneItemId"],
                    "name": i["sourceName"],
                    "enabled": bool(i["sceneItemEnabled"]),
                }
                for i in reversed(it_data.get("sceneItems", []))
            ]
        stats = await self.call("GetStats")
        vcam = await self.call("GetVirtualCamStatus")
        rec = await self.call("GetRecordStatus")
        stream = await self.call("GetStreamStatus")
        return {
            "connected": True,
            "obs_version": self.obs_version,
            "current_scene": current,
            "scenes": scenes,
            "items": items,
            "virtual_cam": bool(vcam.get("outputActive")),
            "recording": bool(rec.get("outputActive")),
            "streaming": bool(stream.get("outputActive")),
            "stats": {
                "fps": round(float(stats.get("activeFps") or 0), 1),
                "cpu": round(float(stats.get("cpuUsage") or 0), 1),
                "mem_mb": round(float(stats.get("memoryUsage") or 0), 0),
                "skipped_frames": int(stats.get("renderSkippedFrames") or 0),
            },
        }

    async def setup_ai_live_scene(
        self, scene_name: str, source_name: str, stage_url: str, width: int = 720, height: int = 1280
    ) -> dict[str, Any]:
        scenes_data = await self.call("GetSceneList")
        existing = {s["sceneName"] for s in scenes_data.get("scenes", [])}
        if scene_name not in existing:
            await self.call("CreateScene", {"sceneName": scene_name})

        # Ensure canvas matches or keep user's choice cleanly; create or update browser source
        input_settings = {
            "url": stage_url,
            "width": int(width),
            "height": int(height),
            "fps": 30,
            "fps_custom": True,
            "reroute_audio": True,
            "shutdown": False,
            "restart_when_active": False,
        }
        items_data = await self.call("GetSceneItemList", {"sceneName": scene_name})
        existing_names = {i["sourceName"] for i in items_data.get("sceneItems", [])}
        if source_name in existing_names:
            await self.call(
                "SetInputSettings",
                {"inputName": source_name, "inputSettings": input_settings, "overlay": True},
            )
        else:
            await self.call(
                "CreateInput",
                {
                    "sceneName": scene_name,
                    "inputName": source_name,
                    "inputKind": "browser_source",
                    "inputSettings": input_settings,
                    "sceneItemEnabled": True,
                },
            )
        await self.call("SetCurrentProgramScene", {"sceneName": scene_name})
        return {"ok": True, "scene_name": scene_name, "source_name": source_name, "stage_url": stage_url}
