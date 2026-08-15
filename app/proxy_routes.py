"""Unified reverse-proxy helpers for a single public listen_port.

Browser-facing entry: listen_port (default 9088)
Internal backends (localhost):
  - Streamlit WebUI  -> /webui/*
  - Toonflow-app     -> /toonflow-app/* plus its absolute /api|/oss|/skills|/assets|/socket.io
MoneyPrinterTurbo API stays on /api/v1/* and other FastAPI routes.
"""

from __future__ import annotations

import asyncio
from typing import Iterable
from urllib.parse import urljoin

import httpx
from fastapi import Request, Response, WebSocket, WebSocketDisconnect
from loguru import logger
from starlette.responses import StreamingResponse
from starlette.websockets import WebSocketState

from app.config import config

_HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }


def _ui_base() -> str:
    host = getattr(config, "ui_internal_host", "127.0.0.1")
    port = int(getattr(config, "ui_internal_port", 18501))
    return f"http://{host}:{port}"


def _toonflow_base() -> str:
    host = getattr(config, "toonflow_internal_host", "127.0.0.1")
    port = int(getattr(config, "toonflow_internal_port", 11588))
    return f"http://{host}:{port}"


def _filter_request_headers(headers: Iterable[tuple[str, str]]) -> dict:
    out = {}
    for k, v in headers:
        if k.lower() in _HOP_BY_HOP:
            continue
        out[k] = v
    return out


def _filter_response_headers(headers: Iterable[tuple[str, str]]) -> dict:
    out = {}
    for k, v in headers:
        if k.lower() in _HOP_BY_HOP:
            continue
        out[k] = v
    return out


def _join_url(base: str, path: str, query: str = "") -> str:
    path = path or ""
    if path.startswith("/"):
        path = path[1:]
    url = urljoin(base.rstrip("/") + "/", path)
    if query:
        url = f"{url}?{query}"
    return url


async def _proxy_http(request: Request, upstream_base: str, upstream_path: str) -> Response:
    url = _join_url(upstream_base, upstream_path, request.url.query)
    body = await request.body()
    headers = _filter_request_headers(request.headers.items())
    headers["host"] = upstream_base.split("://", 1)[-1]

    timeout = httpx.Timeout(connect=3.0, read=300.0, write=120.0, pool=5.0)
    # Windows system proxy often hijacks 127.0.0.1 and returns 502
    client = httpx.AsyncClient(follow_redirects=False, timeout=timeout, trust_env=False)
    try:
        req = client.build_request(
            request.method,
            url,
            headers=headers,
            content=body,
        )
        upstream = await client.send(req, stream=True)
    except httpx.RequestError as exc:
        await client.aclose()
        logger.warning(f"proxy error {url}: {exc}")
        return Response(
            content=f"Upstream unavailable: {upstream_base} ({exc})",
            status_code=502,
            media_type="text/plain; charset=utf-8",
        )

    async def iter_body():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        iter_body(),
        status_code=upstream.status_code,
        headers=_filter_response_headers(upstream.headers.items()),
        media_type=upstream.headers.get("content-type"),
    )


async def _proxy_ws(websocket: WebSocket, upstream_base: str, upstream_path: str) -> None:
    await websocket.accept()
    try:
        import websockets
    except Exception:
        logger.error("package 'websockets' is required for WebSocket reverse proxy")
        await websocket.close(code=1011)
        return

    url = _join_url(
        upstream_base.replace("http://", "ws://").replace("https://", "wss://"),
        upstream_path,
        websocket.url.query,
    )
    extra = [
        (k, v)
        for k, v in websocket.headers.items()
        if k.lower() not in _HOP_BY_HOP
        and k.lower()
        not in {
            "sec-websocket-key",
            "sec-websocket-version",
            "sec-websocket-extensions",
            "sec-websocket-protocol",
        }
    ]
    try:
        async with websockets.connect(
            url,
            additional_headers=extra,
            open_timeout=10,
            max_size=16 * 1024 * 1024,
        ) as upstream_ws:

            async def client_to_upstream():
                try:
                    while True:
                        msg = await websocket.receive()
                        if msg["type"] == "websocket.disconnect":
                            break
                        if msg.get("text") is not None:
                            await upstream_ws.send(msg["text"])
                        elif msg.get("bytes") is not None:
                            await upstream_ws.send(msg["bytes"])
                except WebSocketDisconnect:
                    pass
                except Exception as exc:
                    logger.debug(f"ws client->up: {exc}")

            async def upstream_to_client():
                try:
                    async for message in upstream_ws:
                        if isinstance(message, (bytes, bytearray)):
                            await websocket.send_bytes(message)
                        else:
                            await websocket.send_text(message)
                except Exception as exc:
                    logger.debug(f"ws up->client: {exc}")

            pending = {
                asyncio.create_task(client_to_upstream()),
                asyncio.create_task(upstream_to_client()),
            }
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
    except Exception as exc:
        logger.warning(f"ws proxy error {url}: {exc}")
        try:
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.close(code=1011)
        except Exception:
            pass


def _is_toonflow_abs_path(path: str) -> bool:
    if path.startswith("/api/v1"):
        return False
    if path == "/api" or path.startswith("/api/"):
        return True
    for prefix in ("/oss", "/skills", "/assets", "/socket.io"):
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


def register_proxy_routes(app) -> None:
    """Register HTTP/WS reverse proxies. Call BEFORE catch-all StaticFiles mounts."""

    @app.api_route(
        "/webui",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    @app.api_route(
        "/webui/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    async def proxy_webui_http(request: Request, path: str = ""):
        # Streamlit is launched with --server.baseUrlPath=webui
        up_path = f"webui/{path}" if path else "webui/"
        return await _proxy_http(request, _ui_base(), up_path)

    @app.websocket("/webui")
    @app.websocket("/webui/{path:path}")
    async def proxy_webui_ws(websocket: WebSocket, path: str = ""):
        up_path = f"webui/{path}" if path else "webui/"
        await _proxy_ws(websocket, _ui_base(), up_path)

    @app.api_route("/toonflow-app/__health", methods=["GET", "HEAD"], include_in_schema=False)
    async def toonflow_health():
        probe = _join_url(_toonflow_base(), "atelier-skin.css")
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(connect=1.5, read=2.0, write=2.0, pool=1.5),
                trust_env=False,
            ) as client:
                upstream = await client.head(probe)
                if upstream.status_code >= 500:
                    return Response("upstream error", status_code=502)
                return Response("ok", status_code=200, media_type="text/plain")
        except httpx.RequestError as exc:
            logger.warning(f"toonflow health failed: {exc}")
            return Response(f"upstream down: {exc}", status_code=502, media_type="text/plain")

    @app.api_route(
        "/toonflow-app",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    @app.api_route(
        "/toonflow-app/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    async def proxy_toonflow_entry(request: Request, path: str = ""):
        # strip /toonflow-app prefix -> upstream root
        return await _proxy_http(request, _toonflow_base(), path)

    @app.websocket("/toonflow-app")
    @app.websocket("/toonflow-app/{path:path}")
    async def proxy_toonflow_entry_ws(websocket: WebSocket, path: str = ""):
        await _proxy_ws(websocket, _toonflow_base(), path)

    @app.api_route(
        "/socket.io",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    @app.api_route(
        "/socket.io/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    async def proxy_socketio_http(request: Request, path: str = ""):
        up = f"socket.io/{path}" if path else "socket.io/"
        return await _proxy_http(request, _toonflow_base(), up)

    @app.websocket("/socket.io")
    @app.websocket("/socket.io/{path:path}")
    async def proxy_socketio_ws(websocket: WebSocket, path: str = ""):
        up = f"socket.io/{path}" if path else "socket.io/"
        await _proxy_ws(websocket, _toonflow_base(), up)

    @app.middleware("http")
    async def proxy_toonflow_absolute_paths(request: Request, call_next):
        path = request.url.path
        # Keep MoneyPrinterTurbo API local
        if path.startswith("/api/v1"):
            return await call_next(request)
        if _is_toonflow_abs_path(path):
            return await _proxy_http(request, _toonflow_base(), path.lstrip("/"))
        return await call_next(request)

    logger.info(
        "unified gateway proxies: /webui -> {} | toonflow -> {} (via /toonflow-app + /api|/oss|/skills|/assets|/socket.io)",
        _ui_base(),
        _toonflow_base(),
    )
