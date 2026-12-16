"""Two-person terminal-style chat server (aiohttp). Messages are relayed in memory only."""
import asyncio
import contextlib
import json
import os
import ssl
import sys
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

from aiohttp import WSMsgType, web

from auth import Auth, load_users

PORT = int(os.environ.get("PORT", "3000"))
HOST = os.environ.get("HOST", "127.0.0.1")
TLS_CERT = os.environ.get("TLS_CERT")
TLS_KEY = os.environ.get("TLS_KEY")
BEHIND_PROXY = os.environ.get("TRUST_PROXY") == "1"  # set when behind an HTTPS reverse proxy
SECURE_COOKIE = bool(TLS_CERT) or BEHIND_PROXY
BASE = Path(__file__).resolve().parent
USERS_FILE = os.environ.get("USERS_FILE", str(BASE / "users.json"))
MAX_MSG_LEN = 2000
RATE_LIMIT, RATE_WINDOW = 20, 5.0  # messages per seconds

# Static files are read once at startup and served from memory.
PUBLIC = BASE / "public"
FILES = {
    "/index.html": (PUBLIC / "index.html").read_bytes(),
    "/app.js": (PUBLIC / "app.js").read_bytes(),
    "/style.css": (PUBLIC / "style.css").read_bytes(),
}
FILES["/"] = FILES["/index.html"]
TYPES = {"/app.js": "text/javascript", "/style.css": "text/css"}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
if SECURE_COOKIE:
    SECURITY_HEADERS["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"


class Conn:
    """One connected browser tab."""

    def __init__(self, ws, user, token):
        self.ws, self.user, self.token = ws, user, token
        self.stamps: deque[float] = deque()


def client_ip(request: web.Request) -> str:
    if BEHIND_PROXY:
        xff = request.headers.get("X-Forwarded-For")
        if xff:
            return xff.split(",")[0].strip()
    return request.remote or "unknown"


def same_origin(request: web.Request) -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return True  # non-browser clients; the session cookie is still required
    return urlparse(origin).netloc == request.headers.get("Host")


def json_response(obj, status=200) -> web.Response:
    return web.json_response(obj, status=status)


def set_session_cookie(resp: web.Response, value: str, max_age: int) -> None:
    resp.set_cookie(
        "sid", value, max_age=max_age, path="/", httponly=True, samesite="Strict", secure=SECURE_COOKIE
    )


@web.middleware
async def security_headers(request, handler):
    try:
        resp = await handler(request)
    except web.HTTPException as exc:
        resp = exc
    if not resp.prepared:  # a WebSocket's headers are already sent
        resp.headers.update(SECURITY_HEADERS)
    if isinstance(resp, web.HTTPException):
        raise resp
    return resp


async def static(request: web.Request) -> web.Response:
    path = request.path
    body = FILES[path]
    return web.Response(body=body, content_type=TYPES.get(path, "text/html"), charset="utf-8")


async def api_me(request: web.Request) -> web.Response:
    user = request.app["auth"].get_session(request.cookies.get("sid"))
    return json_response({"user": user}) if user else json_response({"error": "unauthenticated"}, 401)


def _check_post(request: web.Request) -> bool:
    return same_origin(request) and request.content_type == "application/json"


async def api_login(request: web.Request) -> web.Response:
    if not _check_post(request):
        return json_response({"error": "forbidden"}, 403)
    try:
        body = json.loads(await request.read())
        assert isinstance(body, dict)
    except web.HTTPRequestEntityTooLarge:
        return json_response({"error": "bad request"}, 413)
    except Exception:
        return json_response({"error": "bad request"}, 400)
    token, result = await request.app["auth"].login(
        client_ip(request), body.get("username"), body.get("password")
    )
    if token is None:
        if result == "locked":
            return json_response({"error": "too many attempts, try later"}, 429)
        return json_response({"error": "access denied"}, 401)
    resp = json_response({"user": result})
    set_session_cookie(resp, token, 12 * 60 * 60)
    return resp


async def api_logout(request: web.Request) -> web.Response:
    if not _check_post(request):
        return json_response({"error": "forbidden"}, 403)
    token = request.cookies.get("sid")
    request.app["auth"].destroy_session(token)
    for conn in list(request.app["online"].values()):
        if conn.token == token:
            await conn.ws.close(code=4001, message=b"logged out")
    resp = json_response({"ok": True})
    set_session_cookie(resp, "", 0)
    return resp


async def emit(conn: Conn | None, obj: dict) -> None:
    if conn and not conn.ws.closed:
        with contextlib.suppress(ConnectionError, RuntimeError):
            await conn.ws.send_str(json.dumps(obj))


async def ws_handler(request: web.Request) -> web.StreamResponse:
    auth: Auth = request.app["auth"]
    online: dict[str, Conn] = request.app["online"]
    token = request.cookies.get("sid")
    me = auth.get_session(token)
    if not me or not request.headers.get("Origin") or not same_origin(request):
        return web.Response(status=401, text="unauthorized")

    ws = web.WebSocketResponse(heartbeat=30, max_msg_size=8 * 1024)
    await ws.prepare(request)
    conn = Conn(ws, me, token)
    peer = next(name for name in auth.users if name != me)

    # A newer login replaces the older connection for the same user.
    old = online.get(me)
    online[me] = conn
    if old:
        await old.ws.close(code=4000, message=b"replaced by new session")

    await emit(conn, {"type": "hello", "user": me, "peer": peer, "peerOnline": peer in online})
    await emit(online.get(peer), {"type": "presence", "user": me, "online": True})

    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            now = time.monotonic()
            while conn.stamps and now - conn.stamps[0] >= RATE_WINDOW:
                conn.stamps.popleft()
            if len(conn.stamps) >= RATE_LIMIT:
                await emit(conn, {"type": "error", "text": "slow down"})
                continue
            conn.stamps.append(now)

            try:
                m = json.loads(msg.data)
            except ValueError:
                continue
            if not isinstance(m, dict):
                continue
            if not auth.get_session(token):
                await ws.close(code=4001, message=b"session expired")
                break
            text = m.get("text")
            if m.get("type") == "msg" and isinstance(text, str):
                text = text[:MAX_MSG_LEN]
                if not text.strip():
                    continue
                msg_id = m.get("id") if isinstance(m.get("id"), int) else None
                target = online.get(peer)
                delivered = bool(target and not target.ws.closed)
                if delivered:
                    # The sender's name comes from the session, never from the message.
                    await emit(target, {"type": "msg", "from": me, "text": text, "ts": int(time.time() * 1000)})
                await emit(conn, {"type": "ack", "id": msg_id, "delivered": delivered})
    finally:
        if online.get(me) is conn:
            del online[me]
            await emit(online.get(peer), {"type": "presence", "user": me, "online": False})
    return ws


async def purge_loop(app: web.Application):
    async def loop():
        while True:
            await asyncio.sleep(60)
            app["auth"].purge()

    task = asyncio.create_task(loop())
    yield
    task.cancel()


async def close_all(app: web.Application):
    for conn in list(app["online"].values()):
        await conn.ws.close(code=1001, message=b"server shutting down")


def make_app(users: dict[str, str]) -> web.Application:
    app = web.Application(middlewares=[security_headers], client_max_size=2048)
    app["auth"] = Auth(users)
    app["online"] = {}
    for path in FILES:
        app.router.add_get(path, static)
    app.router.add_get("/api/me", api_me)
    app.router.add_post("/api/login", api_login)
    app.router.add_post("/api/logout", api_logout)
    app.router.add_get("/ws", ws_handler)
    app.cleanup_ctx.append(purge_loop)
    app.on_shutdown.append(close_all)
    return app


def main() -> None:
    try:
        users = load_users(USERS_FILE)
    except Exception as e:
        print(f"Cannot load users ({e}). Run: python setup_users.py", file=sys.stderr)
        sys.exit(1)

    ssl_ctx = None
    if TLS_CERT and TLS_KEY:
        ssl_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ssl_ctx.load_cert_chain(TLS_CERT, TLS_KEY)
    if not SECURE_COOKIE and HOST not in ("127.0.0.1", "localhost"):
        print("WARNING: plain HTTP on a non-loopback host. Use TLS_CERT/TLS_KEY or an HTTPS proxy.", file=sys.stderr)

    scheme = "https" if ssl_ctx else "http"
    print(f"secure-chat listening on {scheme}://{HOST}:{PORT}", flush=True)
    web.run_app(make_app(users), host=HOST, port=PORT, ssl_context=ssl_ctx, access_log=None, print=None)


if __name__ == "__main__":
    main()
