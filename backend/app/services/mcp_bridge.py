"""On-demand MCP client and read-only studio server."""
import asyncio
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, SecretStr

router = APIRouter()
LOCAL = {"localhost", "127.0.0.1", "::1"}


def studio_server(engine):
    server = FastMCP("AILive Studio", stateless_http=True, json_response=True,
                     streamable_http_path="/")

    @server.tool()
    def live_status() -> dict:
        """Xem trạng thái phòng live và thời lượng âm thanh đã tạo."""
        state = engine.snapshot()
        return {k: state[k] for k in ("state", "avatar_mode", "stage_ready", "ready_sec", "queue_total")}

    @server.tool()
    def product_summary() -> list[dict]:
        """Xem tên, số giỏ và số đoạn kịch bản của các sản phẩm."""
        return [{k: p.get(k) for k in ("name", "cart_index", "script_count", "is_pinned")}
                for p in engine.db.list_products()]

    return server


class Connection(BaseModel):
    url: str = Field(max_length=2048)
    token: SecretStr = SecretStr("")
    tool: str = Field(default="", max_length=256)
    arguments: dict = Field(default_factory=dict)


def validate_url(url: str):
    target = urlsplit(url)
    if not target.hostname or target.username is not None or target.fragment or (
        target.scheme != "https" and not (target.scheme == "http" and target.hostname in LOCAL)
    ):
        raise ValueError("Chỉ hỗ trợ HTTPS hoặc HTTP trên máy này.")
    return target


@router.post("/api/mcp/connect")
async def connect(body: Connection, request: Request):
    origin = request.headers.get("origin")
    if request.headers.get("x-studio-client") != "1" or (
        origin and origin not in {f"http://{h}:{p}" for h in ("localhost","127.0.0.1") for p in (8765,5173)}
    ):
        raise HTTPException(403, "Chỉ cho phép dashboard trên máy này.")
    try:
        validate_url(body.url)
    except ValueError:
        raise HTTPException(400, "Dùng URL HTTPS hoặc HTTP trên máy này, không kèm thông tin đăng nhập.")
    token = body.token.get_secret_value().strip()
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        async with asyncio.timeout(25), httpx.AsyncClient(
            headers=headers, timeout=15, trust_env=False, follow_redirects=False
        ) as client:
            async with streamable_http_client(body.url, http_client=client) as (reader, writer, _):
                async with ClientSession(reader, writer) as session:
                    info = await session.initialize()
                    if body.tool:
                        result = await session.call_tool(body.tool, body.arguments)
                        content = "\n".join(c.text for c in result.content if c.type == "text")
                        return {"result": content[:24000] or str(result.structuredContent or "Không có văn bản"),
                                "error": bool(result.isError)}
                    tools = []
                    cursor = None
                    for _ in range(10):
                        page = await session.list_tools(cursor=cursor)
                        tools.extend({"name": t.name, "description": t.description or "",
                                      "schema": t.inputSchema} for t in page.tools)
                        cursor = page.nextCursor
                        if not cursor:
                            break
                    return {"name": info.serverInfo.name, "tools": tools, "partial": bool(cursor)}
    except TimeoutError:
        raise HTTPException(504, "Máy chủ MCP phản hồi quá chậm.")
    except Exception:
        raise HTTPException(502, "MCP không phản hồi hợp lệ. Kiểm tra URL, token và hỗ trợ Streamable HTTP.")
