from __future__ import annotations

import time
from fastapi.testclient import TestClient

import app.main as main_mod


def test_spa_routes_and_built_assets():
    with TestClient(main_mod.app) as client:
        r_root = client.get("/")
        assert r_root.status_code == 200
        assert "AILive Studio" in r_root.text

        r_stage = client.get("/stage")
        assert r_stage.status_code == 200
        assert "AILive Studio" in r_stage.text


def test_full_engine_lifecycle_prefetch_and_websocket():
    with TestClient(main_mod.app) as client:
        # Use mock TTS and browser_demo for deterministic fast test
        prev = client.get("/api/settings").json()
        client.patch(
            "/api/settings",
            json={
                "values": {
                    "tts_engine": "mock",
                    "avatar_mode": "browser_demo",
                    "prefetch_depth": 3,
                    "sentence_gap_ms": 50,
                    "llm_api_key": "",
                }
            },
        )
        client.post("/api/stats/reset")

        try:
            with client.websocket_connect("/ws") as ws:
                first = ws.receive_json()
                assert first["type"] == "state"

                st = client.post("/api/engine/start").json()
                assert st["state"] == "running"

                # Simulate T1 noise, T2 FAQ (with duplicate nickname bug), and P0 urgent order
                r1 = client.post("/api/comments/simulate", json={"nickname": "user99112233", "comment": "...."}).json()
                assert r1["tier"] == "T1"

                r2 = client.post(
                    "/api/comments/simulate",
                    json={"nickname": "Mia Store Store 💗", "comment": "Giá sao e"},
                ).json()
                assert r2["tier"] == "T2"
                assert r2["nickname"] == "Mia Store"
                assert "Store Store" not in r2["text_reply"]

                r3 = client.post(
                    "/api/comments/simulate",
                    json={"nickname": "Hải Yến", "comment": "Cho chị chốt 2 thùng nhé!"},
                ).json()
                assert r3["priority"] == 0

                # Wait briefly for prefetch worker to synthesize mock WAVs
                time.sleep(0.8)
                cur = client.get("/api/engine/state").json()
                assert cur["state"] == "running"
                assert cur["stats"]["comments_total"] >= 3
                assert cur["stats"]["comments_t1_filtered"] >= 1
                assert cur["stats"]["comments_t2_faq"] >= 1
                assert any(q["tts_status"] == "ready" for q in cur["queue"]) or (
                    cur["active_item"] and cur["active_item"]["tts_status"] == "ready"
                )

                # Overlay countdown action
                ov = client.post("/api/overlay/countdown", json={"action": "start", "seconds": 600}).json()
                assert ov["countdown_running"] is True
                ov2 = client.post("/api/overlay/countdown", json={"action": "reset", "seconds": 900}).json()
                assert ov2["countdown_running"] is False

                # Export & check secrets masked
                snap = client.get("/api/export?include_secrets=false").json()
                assert snap["version"] == 1
                assert len(snap["products"]) >= 1
                assert snap["settings"]["llm_api_key"] == ""

                # Stop cleanly
                stopped = client.post("/api/engine/stop").json()
                assert stopped["state"] == "idle"
        finally:
            client.patch(
                "/api/settings",
                json={
                    "values": {
                        "tts_engine": prev.get("tts_engine", "edge_tts"),
                        "avatar_mode": prev.get("avatar_mode", "browser_demo"),
                        "prefetch_depth": prev.get("prefetch_depth", 3),
                        "sentence_gap_ms": prev.get("sentence_gap_ms", 200),
                    }
                },
            )
            client.post("/api/stats/reset")
