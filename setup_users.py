"""One-time setup: asks for two usernames/passwords and writes users.json (scrypt hashes, chmod 600)."""
import getpass
import json
import os
import re
import sys
from pathlib import Path

from auth import hash_password

OUT = Path(os.environ.get("USERS_OUT") or Path(__file__).resolve().parent / "users.json")


def main() -> None:
    if OUT.exists() and input("users.json exists. Overwrite? (yes/no): ").strip() != "yes":
        sys.exit(1)
    users = []
    for i in (1, 2):
        username = input(f"User {i} username: ").strip()
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{2,32}", username):
            sys.exit("username: 2-32 chars of a-z A-Z 0-9 _ . -")
        if any(u["username"] == username for u in users):
            sys.exit("usernames must differ")
        password = getpass.getpass(f"User {i} password (min 12 chars, hidden): ")
        if not 12 <= len(password) <= 256:
            sys.exit("password must be 12-256 chars")
        if getpass.getpass("Confirm password: ") != password:
            sys.exit("passwords do not match")
        users.append({"username": username, "hash": hash_password(password)})
    fd = os.open(OUT, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
