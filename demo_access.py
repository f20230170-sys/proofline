"""Make fresh, disposable local identities. Never commit or print these keys."""

import json
import os
import secrets
import sys
from pathlib import Path


def generate(path: Path):
    accounts = [
        dict(
            org=org,
            user=name,
            role=role,
            limit_inr=limit,
            key=secrets.token_urlsafe(32),
        )
        for org in ("north", "south")
        for name, role, limit in (
            ("maya", "maker", 0),
            ("ravi", "reviewer", 5000),
            ("asha", "manager", 1000000),
        )
    ]
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        json.dump(accounts, f, indent=2)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
