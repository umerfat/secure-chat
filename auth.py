"""Authentication: scrypt password hashes, in-memory sessions, per-IP lockout."""
import asyncio
import hashlib
import hmac
import json
import os
import secrets
import time

SESSION_TTL = 12 * 60 * 60  # seconds
MAX_FAILS = 5
LOCKOUT = 15 * 60  # seconds

# Same parameters as the original Node version, so existing users.json hashes still work.
_N, _R, _P, _DKLEN = 32768, 8, 1, 64
_MAXMEM = 64 * 1024 * 1024


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM, dklen=_DKLEN
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, salt_hex, hash_hex = stored.split("$")
    actual = hash_password(password, bytes.fromhex(salt_hex)).split("$")[2]
    return hmac.compare_digest(bytes.fromhex(hash_hex), bytes.fromhex(actual))


def load_users(path: str) -> dict[str, str]:
    with open(path, encoding="utf-8") as f:
        users = json.load(f)
    if not isinstance(users, list) or len(users) != 2:
        raise ValueError("users file must contain exactly two users")
    return {u["username"]: u["hash"] for u in users}


# Verified against unknown usernames so they cost the same time as real ones.
_DUMMY_HASH = hash_password("dummy-password")


class Auth:
    def __init__(self, users: dict[str, str]):
        self.users = users
        self.sessions: dict[str, tuple[str, float]] = {}  # token -> (user, expires)
        self.fails: dict[str, list[float]] = {}  # ip -> [count, locked_until]

    def _is_locked(self, ip: str) -> bool:
        f = self.fails.get(ip)
        if not f or not f[1]:
            return False
        if f[1] > time.time():
            return True
        del self.fails[ip]
        return False

    def _record_fail(self, ip: str) -> None:
        f = self.fails.setdefault(ip, [0, 0.0])
        f[0] += 1
        if f[0] >= MAX_FAILS:
            f[1] = time.time() + LOCKOUT

    async def login(self, ip: str, username, password):
        """Returns (token, user) on success, or (None, 'locked' | 'invalid')."""
        if self._is_locked(ip):
            return None, "locked"
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
            self._record_fail(ip)
            return None, "invalid"
        stored = self.users.get(username)
        # scrypt is CPU-heavy; run it in a thread so the event loop (the chat) keeps moving.
        ok = await asyncio.get_running_loop().run_in_executor(
            None, verify_password, password, stored or _DUMMY_HASH
        )
        if not ok or stored is None:
            self._record_fail(ip)
            return None, "invalid"
        self.fails.pop(ip, None)
        token = secrets.token_hex(32)
        self.sessions[token] = (username, time.time() + SESSION_TTL)
        return token, username

    def get_session(self, token: str | None) -> str | None:
        """Returns the username for a valid token, else None."""
        if not token:
            return None
        s = self.sessions.get(token)
        if not s:
            return None
        if s[1] < time.time():
            del self.sessions[token]
            return None
        return s[0]

    def destroy_session(self, token: str | None) -> None:
        self.sessions.pop(token, None)

    def purge(self) -> None:
        now = time.time()
        for t in [t for t, s in self.sessions.items() if s[1] < now]:
            del self.sessions[t]
        for ip in [ip for ip, f in self.fails.items() if f[1] and f[1] < now]:
            del self.fails[ip]
