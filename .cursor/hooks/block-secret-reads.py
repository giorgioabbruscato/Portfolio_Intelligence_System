#!/usr/bin/env python3
"""beforeReadFile: deny .env, credentials, and private key files."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow .env.example and similar templates
ALLOWED_SUFFIXES = (".example", ".sample", ".template", ".dist")


def is_blocked(file_path: str) -> bool:
    path = Path(file_path)
    name = path.name
    lower = name.lower()
    if lower.startswith(".env") or lower == "env":
        return not any(lower.endswith(s) for s in ALLOWED_SUFFIXES)
    if "credentials" in lower or lower.endswith(".pem") or lower.endswith(".key"):
        # public keys often end in .pub; .key is private-ish
        if lower.endswith(".pub"):
            return False
        return True
    if lower in {"secrets.json", "credentials.json", "service-account.json"}:
        return True
    return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    file_path = (
        payload.get("file_path")
        or payload.get("path")
        or payload.get("filePath")
        or ""
    )
    if file_path and is_blocked(file_path):
        msg = (
            f"Blocked read of sensitive file '{Path(file_path).name}'. "
            "Use .env.example or placeholders; do not load real secrets."
        )
        json.dump(
            {"permission": "deny", "user_message": msg, "agent_message": msg},
            sys.stdout,
        )
        print(file=sys.stdout)
        return 0
    json.dump({"permission": "allow"}, sys.stdout)
    print(file=sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
