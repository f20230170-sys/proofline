"""Synthetic MIME and multipart requests; no mailbox, API providers or outgoing mail."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from test_core import raw
from test_ledger import ledger

import app

EMAIL = "/api/v1/intake/email"
BATCH = "/api/v1/invoices/batch"
MSG = "<invoice-test@synthetic.invalid>"


@pytest.fixture
def client(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    with TestClient(app.app) as http:
        yield http


def mail():
    letter = EmailMessage()
    letter["Message-ID"] = MSG
    letter.set_content("This message body is not invoice evidence.")
    for data, label, mime in [
        (raw(1), "same.pdf", "application/pdf"),
        (b"not a PDF", "memo.txt", "text/plain"),
        (raw(7), "same.pdf", "application/pdf"),
    ]:
        letter.add_attachment(
            data,
            maintype=mime.split("/")[0],
            subtype=mime.split("/")[1],
            filename=label,
        )
    parsed = BytesParser(policy=policy.default).parsebytes(letter.as_bytes())
    return parsed["Message-ID"], [
        (p.get_filename(), p.get_payload(decode=True), p.get_content_type())
        for p in parsed.iter_attachments()
    ]


def deliver(client, files, ids, message=MSG):
    return client.post(
        EMAIL,
        data={"message_id": message, "attachment_ids": ids},
        files=[("files", f) for f in files],
    )


def batch(client, files, key="group-01"):
    return client.post(
        BATCH, headers={"Idempotency-Key": key}, files=[("files", f) for f in files]
    )


def finish():
    while claim := app.claim():
        app.process(claim)


def test_multipart_message(client, store):
    msg, attachments = mail()
    result = deliver(client, attachments, ["part-0", "part-1", "part-2"], msg)
    assert result.status_code == 202, result.text
    a, b, c = result.json()["results"]
    assert [a["file"], b["file"], c["file"]] == ["same.pdf", "memo.txt", "same.pdf"]
    assert a["id"] != c["id"] and b["receipt"] == "INVALID" and "PDF" in b["error"]
    assert [a["receipt"], c["receipt"]] == ["ACCEPTED", "ACCEPTED"]
    finish()
    first, last = [app.detail(x["id"]) for x in [a, c]]
    assert first["status"] == "APPROVED" and last["status"] == "REVIEW"
    assert first["source"] == last["source"] == "Email"
    assert first["intake"]["group"] == last["intake"]["group"]
    assert first["intake"]["part"] != last["intake"]["part"]
    assert MSG not in json.dumps(first)
    assert len(app.overview()["jobs"]) == 2


def test_email_lost_response(client, store):
    msg, attachments = mail()

    async def lose_receipt(scope, receive, send):
        async def lose_first_byte(event):
            if event["type"] == "http.response.start":
                assert event["status"] == 202
                raise httpx.ReadTimeout("accepted but no receipt")
            await send(event)

        await app.app(scope, receive, lose_first_byte)

    with pytest.raises(httpx.ReadTimeout):
        deliver(TestClient(lose_receipt), attachments, ["a", "b", "c"], msg)
    finish()
    before = ledger(store)
    assert before[("PO-101", "LAT5440")] == (0, 0)
    existing = {job["id"] for job in app.overview()["jobs"]}
    retry = deliver(
        client, [("renamed.pdf", attachments[2][1]), attachments[0]], ["c", "a"]
    )
    assert retry.status_code == 202
    receipts = retry.json()["results"]
    assert {r["id"] for r in receipts} == existing and len(existing) == 2
    assert all(r["receipt"] == "REUSED" for r in receipts)
    assert [app.detail(r["id"])["status"] for r in receipts] == ["REVIEW", "APPROVED"]
    conflict, good = deliver(
        client, [attachments[2], attachments[0]], ["a", "d"]
    ).json()["results"]
    assert conflict["receipt"] == "CONFLICT" and "id" not in conflict
    assert good["receipt"] == "ACCEPTED" and good["id"] not in existing
    finish()
    assert app.detail(good["id"])["status"] == "REJECTED"
    assert ledger(store) == before


def test_upload_siblings(client, store):
    valid = ("invoice.pdf", raw(1))
    parts = [
        valid,
        ("note.txt", b"not a PDF"),
        valid,
        ("broken.pdf", b"%PDF-truncated"),
    ]
    result = batch(client, parts)
    assert result.status_code == 202, result.text
    rows = result.json()["results"]
    assert [r["index"] for r in rows] == [0, 1, 2, 3]
    assert [r["receipt"] for r in rows] == [
        "ACCEPTED",
        "INVALID",
        "ACCEPTED",
        "ACCEPTED",
    ]
    assert "id" not in rows[1]
    assert len({r["id"] for r in rows if "id" in r}) == 3
    finish()
    assert [app.detail(r["id"])["status"] for r in rows if "id" in r] == [
        "APPROVED",
        "REJECTED",
        "FAILED",
    ]
    assert ledger(store)[("PO-101", "LAT5440")] == (0, 0)
    assert [r.get("id") for r in batch(client, parts).json()["results"]] == [
        r.get("id") for r in rows
    ]
    assert (
        batch(client, [("other.pdf", raw(7))]).json()["results"][0]["receipt"]
        == "CONFLICT"
    )
    assert app.claim() is None


def test_no_ambiguous_delivery(client):
    data = [("example.pdf", raw(1))] * 2
    for msg, ids in [
        ("", ["a", "b"]),
        (MSG, ["a", "a"]),
        (MSG, ["a"]),
        (MSG, ["a", "  "]),
        ("x" * 513, ["a", "b"]),
    ]:
        assert deliver(client, data, ids, msg).status_code == 422
    assert client.post(BATCH, files={"files": data[0]}).status_code == 422
    assert batch(client, data * 6).status_code == 413
    assert not app.overview()["jobs"]


def test_parallel_replay(client):
    def submit(_):
        return deliver(client, [("same.pdf", raw(1))], ["part-a"]).json()["results"][0]

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(submit, range(2))
    assert {a["receipt"], b["receipt"]} == {"ACCEPTED", "REUSED"}
    assert a["id"] == b["id"]
    assert len(app.overview()["jobs"]) == 1


def test_mailbox_adapter(client):
    # Execute the actual inactive Code node with resolved MIME parts and submit
    # its configured multipart fields to the real API. No n8n server or IMAP.
    config = json.loads(
        (Path(__file__).parents[1] / "automation/invoice.json").read_text()
    )
    _, code, http, counts, failure = config["nodes"]
    assert config["connections"][http["name"]]["main"][1][0]["node"] == failure["name"]
    assert counts["name"] == config["connections"][http["name"]]["main"][0][0]["node"]
    assert config["active"] is False
    params = http["parameters"]
    assert params["url"].endswith(EMAIL)
    assert params["genericAuthType"] == "httpHeaderAuth"
    msg, parts = mail()
    source = {
        "json": {"messageId": msg, "text": "private body"},
        "binary": {
            f"attachment_{n}": {"fileName": name, "mimeType": mime, "data": n}
            for n, (name, _, mime) in enumerate(parts)
        },
    }

    def convert():
        js = (
            "const items=JSON.parse(require('fs').readFileSync(0,'utf8'));const handle=new Function('$input',"
            + json.dumps(code["parameters"]["jsCode"])
            + ");process.stdout.write(JSON.stringify(handle({all:()=>items})))"
        )
        return json.loads(
            subprocess.check_output(
                ["node", "-e", js], input=json.dumps([source]).encode(), timeout=10
            )
        )

    def submit(item):
        data = {}
        files = {}
        for field in params["bodyParameters"]["parameters"]:
            if field.get("parameterType") == "formBinaryData":
                info = item["binary"][field["inputDataFieldName"]]
                files[field["name"]] = parts[info["data"]]
            else:
                name = field["value"].removeprefix("={{ $json.").removesuffix(" }}")
                data[field["name"]] = item["json"][name]
        return client.post(EMAIL, data=data, files=files)

    mapped = convert()
    assert len(mapped) == 3 and "private body" not in str(mapped)
    assert [submit(i).json()["results"][0]["receipt"] for i in mapped] == [
        "ACCEPTED",
        "INVALID",
        "ACCEPTED",
    ]
    assert [submit(i).json()["results"][0]["receipt"] for i in convert()] == [
        "REUSED",
        "INVALID",
        "REUSED",
    ]
    source["json"] = {}
    assert submit(convert()[0]).status_code == 422
    assert len(app.overview()["jobs"]) == 2


def test_upload_limits(client, monkeypatch):
    # Small stand-ins exercise the streaming ceiling without a 36 MB test fixture.
    monkeypatch.setattr(app.intake, "MAX_BODY", 1024)
    assert batch(client, [("a.pdf", b"%PDF-" + b"x" * 1500)]).status_code == 413
    assert not app.overview()["jobs"]
    monkeypatch.setattr(app.intake, "MAX_BODY", 36_000_000)
    monkeypatch.setattr(app.intake, "MAX_FILE", len(raw(1)))
    data = [("big.pdf", raw(1) + b"0"), ("ok.pdf", raw(1))]
    assert [r["receipt"] for r in batch(client, data).json()["results"]] == [
        "INVALID",
        "ACCEPTED",
    ]
    assert len(app.overview()["jobs"]) == 1


def test_retry_after_partial_commit(client, monkeypatch):
    original = app.sql
    calls = 0

    def interrupt(c, q, **p):
        nonlocal calls
        if q.startswith("insert into jobs"):
            calls += 1
            if calls == 2:
                raise TimeoutError("simulated outage")
        return original(c, q, **p)

    files = [("invoice.pdf", raw(1)), ("invoice.pdf", raw(7))]
    with monkeypatch.context() as m:
        m.setattr(app, "sql", interrupt)
        # The interrupted request fails closed, but never reveals driver text.
        failure = batch(client, files)
        assert failure.status_code == 500 and "simulated outage" not in failure.text
    (accepted,) = app.overview()["jobs"]
    first, second = batch(client, files).json()["results"]
    assert first["id"] == accepted["id"] and first["receipt"] == "REUSED"
    assert second["receipt"] == "ACCEPTED"
    finish()
    assert len(app.overview()["jobs"]) == 2


def test_reserved_keys_and_authentication(client, monkeypatch):
    monkeypatch.setenv("WORKSPACE_KEY", "synthetic")
    assert deliver(client, [("one.pdf", raw(1))], ["a"]).status_code == 401
    assert batch(client, [("one.pdf", raw(1))]).status_code == 401
    assert (
        client.post(
            "/api/v1/invoices",
            headers={
                "X-Workspace-Key": "synthetic",
                "Idempotency-Key": app.intake.PREFIX + "guess",
            },
            files={"file": ("one.pdf", raw(1))},
        ).status_code
        == 422
    )
    assert not app.overview()["jobs"]
