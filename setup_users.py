"""Creates users.json (scrypt hashes, chmod 600).

  python setup_users.py                    create both users from scratch
  python setup_users.py --replace NAME     change one user (new name and/or password), keep the other
"""
import argparse
import getpass
import json
import os
import re
import sys
from pathlib import Path

from auth import hash_password

OUT = Path(os.environ.get("USERS_OUT") or Path(__file__).resolve().parent / "users.json")


def prompt_user(label: str, taken: set[str]) -> dict:
    username = input(f"{label} username: ").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{2,32}", username):
        sys.exit("username: 2-32 chars of a-z A-Z 0-9 _ . -")
    if username in taken:
        sys.exit("usernames must differ")
    password = getpass.getpass(f"{label} password (min 12 chars, hidden): ")
    if not 12 <= len(password) <= 256:
        sys.exit("password must be 12-256 chars")
    if getpass.getpass("Confirm password: ") != password:
        sys.exit("passwords do not match")
    return {"username": username, "hash": hash_password(password)}


def write(users: list[dict]) -> None:
    fd = os.open(OUT, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)  # the mode above only applies when the file is created
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)
    print(f"Wrote {OUT}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replace", metavar="USERNAME", help="replace this existing user, keep the other one")
    args = parser.parse_args()

    if args.replace:
        users = json.loads(OUT.read_text(encoding="utf-8"))
        names = [u["username"] for u in users]
        if args.replace not in names:
            sys.exit(f"no such user '{args.replace}' (have: {', '.join(names)})")
        kept = [u for u in users if u["username"] != args.replace]
        replacement = prompt_user(f"New user replacing '{args.replace}'", {u["username"] for u in kept})
        write([replacement if u["username"] == args.replace else u for u in users])
        return

    if OUT.exists() and input("users.json exists. Overwrite? (yes/no): ").strip() != "yes":
        sys.exit(1)
    users: list[dict] = []
    for i in (1, 2):
        users.append(prompt_user(f"User {i}", {u["username"] for u in users}))
    write(users)


if __name__ == "__main__":
    main()
