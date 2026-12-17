from fastapi.testclient import TestClient
from app.main import app


def test_studio_mcp():
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        def invoke(method, params):
            response = client.post("/mcp/", headers={"accept":"application/json, text/event-stream"},
                json={"jsonrpc":"2.0", "id":1, "method":method, "params":params})
            return response.json()["result"]
        assert {t["name"] for t in invoke("tools/list", {})["tools"]} == {"live_status","product_summary"}
        assert not invoke("tools/call", {"name":"live_status","arguments":{}})["isError"]
        assert not invoke("tools/call", {"name":"product_summary","arguments":{}})["isError"]


def test_no_untrusted_origin_or_plaintext():
    with TestClient(app) as client:
        body = {"url":"http://example.org/mcp"}
        headers = {"x-studio-client":"1"}
        assert client.post("/api/mcp/connect",json=body,headers=headers).status_code == 400
        headers["origin"] = "https://example.org"
        assert client.post("/api/mcp/connect",json=body,headers=headers).status_code == 403
