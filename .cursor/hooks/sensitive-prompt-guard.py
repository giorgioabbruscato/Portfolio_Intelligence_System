#!/usr/bin/env python3
"""beforeSubmitPrompt: block prompts that look like they contain secrets."""
from __future__ import annotations

import json
import re
import sys

CHECKS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |PGP )?PRIVATE KEY-----",
            re.I,
        ),
        "private key",
    ),
    (re.compile(r"(^|[^A-Za-z0-9_-])sk-[A-Za-z0-9_-]{32,}"), "OpenAI API key"),
    (re.compile(r"OPENAI_API_KEY\s*=\s*\S+", re.I), "OPENAI_API_KEY assignment"),
    (
        re.compile(
            r"postgresql(?:\+\w+)?://[^:\s]+:[^@\s]+@",
            re.I,
        ),
        "DB connection string with password",
    ),
    (re.compile(r"(^|[^A-Za-z0-9_])(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{30,}"), "GitHub token"),
    (re.compile(r"(^|[^A-Za-z0-9_-])xox[baprs]-[A-Za-z0-9-]{20,}"), "Slack token"),
    (re.compile(r"(^|[^A-Za-z0-9_])(AKIA|ASIA)[A-Z0-9]{16}"), "AWS access key ID"),
]


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    prompt = payload.get("prompt") or ""
    matches: list[str] = []
    for pattern, label in CHECKS:
        if pattern.search(prompt):
            matches.append(label)
    if matches:
        message = (
            "This prompt appears to contain sensitive data ("
            + ", ".join(matches)
            + "). Remove or replace the sensitive value before resubmitting."
        )
        json.dump({"continue": False, "user_message": message}, sys.stdout)
        print(file=sys.stdout)
        return 0
    json.dump({"continue": True}, sys.stdout)
    print(file=sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
