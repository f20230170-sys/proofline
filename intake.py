"""Bounded multipart delivery. A receipt acknowledges storage, never approval."""

import hashlib
import json

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.routing import APIRoute

MAX_FILE = 12_000_000
MAX_PARTS = 10
MAX_BODY = 36_000_000
PREFIX = "attachment:v1:"


class LimitedMultipart(APIRoute):
    """Bound bytes before spooling, including uploads without Content-Length."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def bounded(request: Request):
            seen = 0

            async def receive():
                nonlocal seen
                event = await request.receive()
                seen += len(event.get("body", b""))
                if seen > MAX_BODY:
                    raise HTTPException(413, "Multipart request exceeds 36 MB")
                return event

            return await handler(Request(request.scope, receive))

        return bounded


def identifier(value):
    value = value.strip()
    if not value or len(value) > 512 or not value.isprintable():
        raise HTTPException(
            422, "Supply a stable identifier of 1–512 printable characters"
        )
    return value


def fingerprint(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def deliver(enqueue, files, source, group, parts):
    if len(files) > MAX_PARTS:
        raise HTTPException(413, "Submit up to 10 files per request")
    if len(files) != len(parts):
        raise HTTPException(422, "Supply one attachment ID for each file")
    group = fingerprint(source, identifier(group))
    parts = [identifier(p) for p in parts]
    if len(set(parts)) != len(parts):
        raise HTTPException(422, "Attachment IDs must be distinct within a message")

    results = []
    for index, (file, part) in enumerate(zip(files, parts, strict=True)):
        name = (file.filename or "").replace("\\", "/").split("/")[-1]
        name = "".join(c for c in name if c.isprintable())[:255] or "attachment"
        row = {"index": index, "file": name}
        ref = {"group": group, "part": fingerprint(group, part)}
        try:
            job, reused = enqueue(
                file.file.read(MAX_FILE + 1),
                name,
                PREFIX + ref["part"],
                source,
                intake_ref=ref,
            )
            row.update(id=job, receipt="REUSED" if reused else "ACCEPTED")
        except HTTPException as exc:
            if exc.status_code not in (409, 422):
                raise
            row.update(
                receipt="CONFLICT" if exc.status_code == 409 else "INVALID",
                error=exc.detail,
            )
        results.append(row)
    return {"results": results}


def routes(enqueue):
    router = APIRouter(route_class=LimitedMultipart)

    @router.post("/intake/email", status_code=202)
    def email(
        files: list[UploadFile] = File(),
        message_id: str = Form(),
        attachment_ids: list[str] = Form(),
    ):
        return deliver(enqueue, files, "Email", message_id, attachment_ids)

    @router.post("/invoices/batch", status_code=202)
    def batch(files: list[UploadFile] = File(), idempotency_key: str = Header()):
        return deliver(
            enqueue,
            files,
            "Upload",
            idempotency_key,
            [str(i) for i in range(len(files))],
        )

    return router
