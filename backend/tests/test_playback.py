import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

import pytest
import httpx
from app.services import live_engine as live
from app.services.livetalking_client import LiveTalkingClient


def test_single_stage_lease():
    lt = LiveTalkingClient()
    assert not lt.claim(77)
    lt.pending_sessions = {1: time.monotonic()+30, 2: time.monotonic()+30}
    assert lt.claim(1) and lt.claim(1)
    assert not lt.claim(2)
    assert lt.sessionid == 1
    lt.lease_until = 0
    assert not lt.stage_ready
    lt.pending_sessions[2] = time.monotonic()+30
    assert lt.claim(2)
    assert not lt.claim(1)


def test_invalid_tts_never_plays_silence(tmp_path, monkeypatch):
    broken = tmp_path / "bad.wav"
    broken.write_bytes(b"bad")
    speech = AsyncMock(return_value={"audio_path": broken})
    monkeypatch.setattr(live, "synthesize_speech", speech)
    engine = live.LiveEngine(MagicMock())
    engine.broadcast_state = AsyncMock()
    engine.log = AsyncMock()
    item = live.QueueItem("1", 1, 1, "manual", "Xin chào", "Xin chào")
    asyncio.run(engine._synthesize_item(item, {}))
    assert item.tts_status == "failed" and item.audio_path is None
    assert speech.await_count == 2
    assert all("engine_override" not in c.kwargs for c in speech.await_args_list)


def test_transport_failure_is_unknown(monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient, "post", AsyncMock(side_effect=httpx.ReadTimeout("offline")))
    assert asyncio.run(LiveTalkingClient().is_speaking("http://localhost")) is None


def test_rejected_audio_http_200():
    r = httpx.Response(200, json={"code": -1}, request=httpx.Request("POST", "http://localhost"))
    with pytest.raises(ValueError):
        LiveTalkingClient.checked(r)


def test_failed_head_stays_in_queue():
    async def run():
        engine = live.LiveEngine(MagicMock())
        engine.state = "running"
        engine._refill_script_queue = MagicMock()
        engine.log = AsyncMock()
        engine.broadcast = AsyncMock()
        item = live.QueueItem("1", 1, 1, "manual", "Xin chào", "Xin chào", tts_status="failed")
        engine.queue.append(item)
        async def verify():
            assert engine.state == "paused" and engine.playback_error
            engine.state = "idle"
        engine.broadcast_state = verify
        await asyncio.wait_for(engine._playback_loop(), 1)
        assert engine.queue == [item] and engine.active_item is None
        engine.broadcast.assert_not_called()
    asyncio.run(run())
