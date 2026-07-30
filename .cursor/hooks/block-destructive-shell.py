#!/usr/bin/env python3
"""beforeShellExecution: deny common destructive / irreversible commands."""
from __future__ import annotations

import json
import re
import sys

PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"git\s+push\s+.*--force", re.I), "git push --force"),
    (re.compile(r"git\s+push\s+-f\b", re.I), "git push -f"),
    (re.compile(r"git\s+reset\s+--hard", re.I), "git reset --hard"),
    (re.compile(r"git\s+rebase\s+-i\b", re.I), "git rebase -i"),
    (re.compile(r"docker\s+compose\s+down\s+[^\n]*-v\b", re.I), "docker compose down -v"),
    (re.compile(r"docker-compose\s+down\s+[^\n]*-v\b", re.I), "docker-compose down -v"),
    (re.compile(r"\brm\s+(-[a-zA-Z]*f[a-zA-Z]*\s+)*(/|~|/Users|/home)\b"), "rm -rf on system path"),
    (re.compile(r"\brm\s+-rf\s+/\s*$"), "rm -rf /"),
]


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    command = payload.get("command") or ""
    for pattern, label in PATTERNS:
        if pattern.search(command):
            msg = (
                f"Blocked destructive shell pattern ({label}). "
                "Ask the user explicitly before running irreversible commands."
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
