# secure-chat

Private two-person, terminal-style chat (Python + aiohttp). Exactly two accounts; nobody else can log in.

## Run locally
```
python3.13 -m venv ~/.venvs/secure-chat          # outside OneDrive on purpose
~/.venvs/secure-chat/bin/pip install -r requirements.txt
~/.venvs/secure-chat/bin/python setup_users.py   # creates users.json (scrypt hashes, chmod 600)
~/.venvs/secure-chat/bin/python server.py        # http://127.0.0.1:3000
~/.venvs/secure-chat/bin/python test_smoke.py    # end-to-end smoke test
```

## Settings (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `HOST` / `PORT` | `127.0.0.1` / `3000` | Where to listen |
| `USERS_FILE` | `./users.json` | Users file |
| `TLS_CERT` / `TLS_KEY` | unset | Serve HTTPS directly |
| `TRUST_PROXY` | unset | Set to `1` behind an HTTPS reverse proxy (Caddy/nginx); trusts `X-Forwarded-For` |

## Security notes
- scrypt password hashing, constant-time compare, equal cost for unknown users (run in a thread so chat is never blocked).
- 5 failed logins per IP → 15 min lockout. Sessions: random 256-bit token, HttpOnly + SameSite=Strict (+Secure on HTTPS), 12h expiry.
- WebSocket requires a valid session and a same-site Origin; the sender's name is set by the server.
- Strict CSP, no inline scripts, all messages rendered via `textContent`.
- Messages are relayed in memory only (never written to disk). If the peer is offline the message is not delivered.
- Not end-to-end encrypted: the server can see messages. Use HTTPS for anything beyond localhost.
- Sessions are in memory: restarting the server logs everyone out.
