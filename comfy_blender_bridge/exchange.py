"""Short-lived, loopback-only graph transfers. All mutation runs on the aiohttp event loop."""

import asyncio
import ipaddress
import secrets
import time
from urllib.parse import urlsplit

from aiohttp import web

MAX_BYTES = 8 * 1024 * 1024
MAX_SESSIONS = 8
TTL = 1800
sessions = {}


def local_request(request):
    try:
        if not ipaddress.ip_address(request.remote).is_loopback:
            return False
        if urlsplit("//" + request.host).hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            return False
    except (TypeError, ValueError):
        return False
    origin = request.headers.get("Origin")
    return origin is None or origin == f"{request.scheme}://{request.host}"


def response(**data):
    return web.json_response(data, headers={"Cache-Control": "no-store"})


async def exchange(request):
    if not local_request(request) or request.content_type != "application/json":
        raise web.HTTPForbidden()
    if request.content_length is None or request.content_length > MAX_BYTES:
        raise web.HTTPRequestEntityTooLarge(
            max_size=MAX_BYTES, actual_size=request.content_length or 0
        )
    try:
        data = await request.clone(client_max_size=MAX_BYTES).json()
    except (ValueError, RecursionError):
        raise web.HTTPBadRequest()
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    op = data.get("op")
    if op == "hello":
        return response(protocol=1)
    now = time.monotonic()
    if op == "open":
        for key in list(sessions):
            if now - sessions[key]["seen"] > 90:
                sessions.pop(key)
        if request.headers.get("Origin") or len(sessions) >= MAX_SESSIONS:
            raise web.HTTPForbidden()
        payload = data.get("data")
        if not isinstance(payload, dict) or not isinstance(payload.get("prompt"), dict):
            raise web.HTTPBadRequest()
        key = secrets.token_urlsafe(32)
        owner = secrets.token_urlsafe(32)
        sessions[key] = dict(owner=owner, payload=payload, result=None, seen=now)
        asyncio.get_running_loop().call_later(TTL, sessions.pop, key, None)
        return response(key=key, owner=owner)
    key = data.get("key")
    item = sessions.get(key) if isinstance(key, str) else None
    if not item or now - item["seen"] > 90:
        if item:
            sessions.pop(key)
        raise web.HTTPGone()
    if op == "read" and item["payload"] is not None:
        payload = item["payload"]
        item["payload"] = None
        return response(data=payload)
    if op == "send" and item["payload"] is None and item["result"] is None:
        result = data.get("data")
        if not isinstance(result, dict):
            raise web.HTTPBadRequest()
        if not isinstance(result.get("error"), str) and not (
            isinstance(result.get("workflow"), dict)
            and isinstance(result.get("prompt"), dict)
        ):
            raise web.HTTPBadRequest()
        item["result"] = result
        return response(sent=True)
    if data.get("owner") != item["owner"]:
        raise web.HTTPForbidden()
    if op == "close":
        sessions.pop(key)
        return response(closed=True)
    if op == "poll":
        item["seen"] = now
        if item["result"] is not None:
            sessions.pop(key)
        return response(opened=item["payload"] is None, data=item["result"])
    raise web.HTTPConflict()
