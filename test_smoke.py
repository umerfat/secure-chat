"""End-to-end smoke test: starts the server with a temp users file and exercises auth + chat.
Run: python test_smoke.py"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import aiohttp

from auth import hash_password

PORT = 3999
BASE = f"http://127.0.0.1:{PORT}"
HERE = Path(__file__).resolve().parent


async def login(http, username, password):
    async with http.post(f"{BASE}/api/login", json={"username": username, "password": password}) as r:
        cookie = r.headers.get("Set-Cookie", "").split(";")[0]
        return r.status, cookie


async def open_ws(http, cookie, origin=BASE):
    headers = {"Cookie": cookie}
    if origin:
        headers["Origin"] = origin
    ws = await http.ws_connect(f"{BASE}/ws", headers=headers)
    ws.msgs = []

    async def pump():
        async for m in ws:
            if m.type == aiohttp.WSMsgType.TEXT:
                ws.msgs.append(json.loads(m.data))

    ws.task = asyncio.create_task(pump())
    return ws


async def expect_401(http, cookie, origin, why):
    try:
        await open_ws(http, cookie, origin)
    except aiohttp.WSServerHandshakeError as e:
        assert e.status == 401, f"{why}: got {e.status}"
        return
    raise AssertionError(f"{why}: websocket should have been refused")


async def run():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as http:
        r = await http.get(f"{BASE}/")
        assert r.status == 200 and r.headers.get("Content-Security-Policy")
        assert (await http.get(f"{BASE}/api/me")).status == 401

        await expect_401(http, "", BASE, "ws without session")
        assert (await login(http, "alice", "wrong"))[0] == 401
        assert (await login(http, "mallory", "whatever-12345"))[0] == 401

        status, a = await login(http, "alice", "alice-password-123")
        _, b = await login(http, "bob", "bob-password-4567")
        assert status == 200 and a.startswith("sid=")
        assert (await http.get(f"{BASE}/api/me", headers={"Cookie": a})).status == 200

        await expect_401(http, a, "http://evil.example", "cross-origin ws")
        await expect_401(http, a, None, "ws with no Origin")

        r = await http.post(f"{BASE}/api/login", data="x=1", headers={"Content-Type": "text/plain"})
        assert r.status == 403, "login must require JSON content type"
        r = await http.post(f"{BASE}/api/login", data=b"{" + b"a" * 5000, headers={"Content-Type": "application/json"})
        assert r.status in (400, 413), "oversized body must be refused"

        wa = await open_ws(http, a)
        await asyncio.sleep(0.1)
        wb = await open_ws(http, b)
        await asyncio.sleep(0.1)
        assert any(m["type"] == "presence" and m["user"] == "bob" and m["online"] for m in wa.msgs)

        await wa.send_str(json.dumps({"type": "msg", "id": 1, "text": "hello bob"}))
        await asyncio.sleep(0.1)
        assert any(m["type"] == "msg" and m["from"] == "alice" and m["text"] == "hello bob" for m in wb.msgs)
        assert any(m["type"] == "ack" and m["id"] == 1 and m["delivered"] for m in wa.msgs)

        # sender identity cannot be spoofed
        await wb.send_str(json.dumps({"type": "msg", "id": 2, "text": "x", "from": "alice"}))
        await asyncio.sleep(0.1)
        assert any(m["type"] == "msg" and m["from"] == "bob" for m in wa.msgs)

        await wb.close()
        await asyncio.sleep(0.2)
        await wa.send_str(json.dumps({"type": "msg", "id": 3, "text": "anyone?"}))
        await asyncio.sleep(0.1)
        assert any(m["type"] == "ack" and m["id"] == 3 and m["delivered"] is False for m in wa.msgs)

        # a second login for the same user replaces the first connection
        _, a2 = await login(http, "alice", "alice-password-123")
        wa2 = await open_ws(http, a2)
        await asyncio.sleep(0.2)
        assert wa.closed and wa.close_code == 4000, f"old connection should close with 4000, got {wa.close_code}"

        # logout ends the session and closes its socket
        r = await http.post(f"{BASE}/api/logout", json={}, headers={"Cookie": a2})
        assert r.status == 200
        await asyncio.sleep(0.2)
        assert wa2.closed and wa2.close_code == 4001
        assert (await http.get(f"{BASE}/api/me", headers={"Cookie": a2})).status == 401

        # lockout after repeated failures
        last = None
        for _ in range(6):
            last = (await login(http, "bob", "bad"))[0]
        assert last == 429, f"expected 429 lockout, got {last}"
    print("all checks passed")


def main():
    fd, tmp = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(
            [
                {"username": "alice", "hash": hash_password("alice-password-123")},
                {"username": "bob", "hash": hash_password("bob-password-4567")},
            ],
            f,
        )
    env = {**os.environ, "PORT": str(PORT), "USERS_FILE": tmp}
    srv = subprocess.Popen([sys.executable, "server.py"], cwd=HERE, env=env)
    try:
        import time
        time.sleep(1.5)
        asyncio.run(run())
    except AssertionError as e:
        print("FAIL:", e)
        sys.exit(1)
    finally:
        srv.terminate()
        srv.wait()
        os.unlink(tmp)


if __name__ == "__main__":
    main()
