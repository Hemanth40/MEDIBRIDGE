"""Lightweight HTTP + WebSocket reverse proxy routing a single ngrok tunnel
between FastAPI backend (:8000) and Expo Metro bundler (:8081).
"""

import asyncio
from contextlib import asynccontextmanager
import os

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect
import uvicorn
import websockets

BACKEND_HTTP = os.getenv("MEDIBRIDGE_BACKEND_URL", "http://127.0.0.1:8000")
BACKEND_WS = BACKEND_HTTP.replace("http://", "ws://").replace("https://", "wss://")
EXPO_HTTP = os.getenv("MEDIBRIDGE_EXPO_URL", "http://127.0.0.1:8081")
EXPO_WS = EXPO_HTTP.replace("http://", "ws://").replace("https://", "wss://")

BACKEND_PREFIXES = ("/api/", "/health", "/docs", "/redoc", "/openapi.json")
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
}


def _is_backend_path(path: str) -> bool:
    return any(path == p or path.startswith(p) for p in BACKEND_PREFIXES)


@asynccontextmanager
async def lifespan(app: Starlette):
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(120.0), follow_redirects=False)
    yield
    await app.state.http.aclose()


async def proxy_http(request: Request) -> Response:
    path = request.url.path
    target_base = BACKEND_HTTP if _is_backend_path(path) else EXPO_HTTP
    query = f"?{request.url.query}" if request.url.query else ""
    target_url = f"{target_base}{path}{query}"

    client_ip = request.client.host if request.client else "127.0.0.1"
    prior_xff = request.headers.get("x-forwarded-for", "").strip()
    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in {"host", "content-length", "x-forwarded-for", "x-real-ip"}
    }
    headers["x-forwarded-for"] = f"{prior_xff}, {client_ip}" if prior_xff else client_ip
    headers["x-real-ip"] = prior_xff.split(",", 1)[0].strip() if prior_xff else client_ip
    if not _is_backend_path(path) and "host" in request.headers:
        # Preserve original Host for Expo Go manifest URL generation
        headers["x-forwarded-host"] = request.headers["host"]
        headers["host"] = request.headers["host"]

    body = await request.body()
    client: httpx.AsyncClient = request.app.state.http

    try:
        upstream_req = client.build_request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=body,
        )
        upstream_resp = await client.send(upstream_req, stream=True)
    except httpx.ConnectError:
        service = "FastAPI backend (:8000)" if _is_backend_path(path) else "Expo Metro (:8081)"
        return Response(
            content=f"MediBridge gateway: {service} is not running.",
            status_code=503,
            media_type="text/plain",
        )

    resp_headers = {
        k: v
        for k, v in upstream_resp.headers.items()
        if k.lower() not in HOP_BY_HOP
    }

    async def stream_body():
        try:
            async for chunk in upstream_resp.aiter_bytes():
                yield chunk
        finally:
            await upstream_resp.aclose()

    return StreamingResponse(
        stream_body(),
        status_code=upstream_resp.status_code,
        headers=resp_headers,
    )


async def proxy_ws(websocket: WebSocket) -> None:
    path = websocket.url.path
    target_base = BACKEND_WS if _is_backend_path(path) else EXPO_WS
    query = f"?{websocket.url.query}" if websocket.url.query else ""
    target_url = f"{target_base}{path}{query}"

    fwd_headers = {}
    auth_hdr = websocket.headers.get("authorization")
    if auth_hdr:
        fwd_headers["Authorization"] = auth_hdr

    await websocket.accept()
    try:
        async with websockets.connect(
            target_url, additional_headers=fwd_headers or None
        ) as upstream:
            async def client_to_upstream() -> None:
                try:
                    while True:
                        msg = await websocket.receive()
                        if "text" in msg and msg["text"] is not None:
                            await upstream.send(msg["text"])
                        elif "bytes" in msg and msg["bytes"] is not None:
                            await upstream.send(msg["bytes"])
                        elif msg.get("type") == "websocket.disconnect":
                            break
                except WebSocketDisconnect:
                    pass

            async def upstream_to_client() -> None:
                try:
                    async for msg in upstream:
                        if isinstance(msg, bytes):
                            await websocket.send_bytes(msg)
                        else:
                            await websocket.send_text(msg)
                except Exception:
                    pass

            t1 = asyncio.create_task(client_to_upstream())
            t2 = asyncio.create_task(upstream_to_client())
            done, pending = await asyncio.wait(
                {t1, t2}, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            for task in done:
                _ = task.exception() if not task.cancelled() else None
    except Exception:
        await websocket.close()


app = Starlette(
    lifespan=lifespan,
    routes=[
        WebSocketRoute("/{path:path}", proxy_ws),
        Route("/{path:path}", proxy_http, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
        Route("/", proxy_http, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
    ],
)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8090, log_level="warning")
