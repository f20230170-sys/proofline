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


def walkthrough():
    """Native synthetic walkthrough only. Normal app and Compose never mount this."""
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    import app

    if (
        os.getenv("PROOFLINE_DEPLOYMENT") != "lightweight"
        or app.db.dialect.name != "sqlite"
    ):
        raise RuntimeError("The walkthrough needs a disposable lightweight ledger")
    session = secrets.token_urlsafe(32)

    demo = FastAPI(
        lifespan=app.lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )

    @demo.middleware("http")
    async def local_login(request, call_next):
        host = request.headers.get("host")
        local = (
            request.client
            and request.client.host == "127.0.0.1"
            and host in ("127.0.0.1:8000", "localhost:8000")
        )
        if request.url.path == "/api/demo/login":
            if (
                not local
                or request.method != "POST"
                or request.headers.get("origin") != "http://" + host
            ):
                return JSONResponse({}, status_code=403)
            return JSONResponse(
                {"session": session}, headers={"Cache-Control": "no-store"}
            )
        if not local:
            return await call_next(request)
        # Only this process's temporary token maps to the fixed, synthetic user.
        # Pass through the normal role, company and maker-checker controls.
        if secrets.compare_digest(
            request.headers.get("x-workspace-key", "").encode(), session.encode()
        ):
            account = next(
                m for m in app.directory if (m.org, m.user) == ("north", "asha")
            )
            request.scope["headers"] = [
                (name, value)
                for name, value in request.scope["headers"]
                if name != b"x-workspace-key"
            ] + [(b"x-workspace-key", account.key.get_secret_value().encode())]
        response = await call_next(request)
        if response.status_code == 401:
            response.headers["X-Proofline-Login"] = "demo"
        return response

    demo.mount("/", app.app)
    return demo


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
