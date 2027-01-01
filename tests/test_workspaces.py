"""Synthetic staff and POs only. Scope reads and writes, not just the dashboard."""

import json

import pytest
from fastapi.testclient import TestClient
from ledger_factory import rows
from sqlalchemy import text
from test_core import raw
from test_posting_guard import register_file

import app
import demo_access
import reconciliation
import storage
from access import load_directory


@pytest.fixture
def team(store, tmp_path, monkeypatch):
    path = tmp_path / "people.json"
    demo_access.generate(path)
    monkeypatch.setenv("PROOFLINE_ACCESS_FILE", str(path))
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    keys = {(a["org"], a["user"]): a["key"] for a in json.loads(path.read_text())}
    with TestClient(app.app) as client:

        def send(user, method, path, org="north", **kwargs):
            return client.request(
                method,
                "/api/v1/" + path,
                headers={
                    "X-Workspace-Key": keys[org, user],
                    **kwargs.pop("headers", {}),
                },
                **kwargs,
            )

        yield send


def submit(team, n, org="north", user="maya"):
    res = team(
        user,
        "POST",
        "invoices",
        org,
        headers={"Idempotency-Key": "same"},
        files={"file": ("sample.pdf", raw(n))},
    )
    assert res.status_code == 202, res.text
    return res.json()["id"]


def decide(team, user, i, action, org="north", **body):
    if "revision" not in body:
        body["revision"] = lookup(team, i, user, org).get("review_revision")
    return team(
        user,
        "POST",
        f"reviews/{i}/{action}",
        org,
        json={"note": "Checked against the synthetic source", **body},
    )


def lookup(team, i, user="asha", org="north"):
    return team(user, "GET", f"invoices/{i}", org).json()


def balance(team, org="north"):
    lines = team("maya", "GET", "overview", org).json()["pos"]
    lamp = next(line for line in lines if line["po"] == "PO-707")
    return int(float(lamp["qty_left"])), int(float(lamp["net_left"]))


def test_company_isolation(team, store):
    one = submit(team, 1)
    assert submit(team, 1) == one
    two = submit(team, 1, "south")
    assert one != two
    for _ in range(2):
        app.process(app.claim())
    assert app.claim() is None
    for org, i in (("north", one), ("south", two)):
        row = lookup(team, i, org=org)
        assert row["status"] == "APPROVED" and not row["ex"].get("cached")
        assert row["lookup"]["status"] == "MATCH" and row["lookup"]["sql_rows"] == 1
        overview = team("maya", "GET", "overview", org).json()
        assert [j["id"] for j in overview["jobs"]] == [i]
        assert overview["access"] == dict(
            org=org, user="maya", role="maker", limit_inr=0
        )
        assert team("maya", "GET", f"invoices/{i}/document", org).content == raw(1)
    for suffix in ("", "/document", "/page/1", "/trace", "/evidence", "/events"):
        assert (
            team("asha", "GET", f"invoices/{one}{suffix}", "south").status_code == 404
        )
    assert team("asha", "POST", f"invoices/{one}/reprocess", "south").status_code == 404
    assert decide(team, "asha", one, "reject", "south").status_code == 404
    assert app.org() == "local"
    with store.begin() as c:
        for table in ["files", "cache", "outbox", "item_allocations"]:
            assert sorted(c.execute(text(f"select org from {table}")).scalars()) == [
                "north",
                "south",
            ]


def test_confirmations_require_correct_workspace(team, store):

    url = "procurement/confirm-openings"
    with store.begin() as c:
        c.execute(text("update po_openings set origin='legacy' where ref=0"))
    for user in ("maya", "ravi"):
        assert (
            team(
                user,
                "POST",
                url,
                files=register_file(rows[0]),
                headers={"X-Manager-Key": "forged"},
            ).status_code
            == 403
        )
    assert team("asha", "POST", url, files=register_file(rows[0])).status_code == 200
    with store.connect() as c:
        assert c.execute(
            text("select org,actor,ref from opening_confirmations")
        ).all() == [("north", "asha", 0)]
    for company, status in [("north", "BALANCED"), ("south", "UNVERIFIED")]:
        summary = team("asha", "GET", "procurement/reconciliation", company).json()
        assert summary["status"] == status


def test_company_policies(team):
    for user in ("maya", "ravi"):
        assert (
            team(
                user,
                "PUT",
                "rules",
                json={"tolerance": "5"},
                headers={"X-Manager-Key": "forged"},
            ).status_code
            == 403
        )
    assert team("asha", "PUT", "rules", json={"tolerance": "5"}).status_code == 200
    url = "procurement/reconciliation"
    for user in ("maya", "ravi"):
        assert (
            team(user, "GET", url, headers={"X-Manager-Key": "forged"}).status_code
            == 403
        )
    north = submit(team, 7)
    south = submit(team, 7, "south")
    for _ in range(2):
        app.process(app.claim())
    assert lookup(team, north)["status"] == "APPROVED"
    assert lookup(team, south, org="south")["status"] == "REVIEW"
    assert balance(team) == (5, 4750)
    assert balance(team, "south") == (10, 10000)
    for company, count, left in [("north", 1, "4750"), ("south", 0, "10000")]:
        report = team("asha", "GET", url, company).json()
        assert report["status"] == "BALANCED" and report["postings"] == count
        (lamp,) = [item for item in report["lines"] if item["po"] == "PO-707"]
        # The northern posting consumed 5250, not the nominal 5000.
        assert lamp["expected"]["net"] == left
        assert lamp["recorded"] == lamp["expected"] == lamp["sql_balance"]
        assert lamp["parity"] == "MATCH"
        assert "org" not in lamp and "actor" not in lamp


def pending(team):
    i = submit(team, 7)
    app.process(app.claim())
    data = lookup(team, i)["ex"]["data"]
    data["items"][0].update(price="1000", net="5000")
    data.update(subtotal="5000", tax="900", total="5900")
    assert decide(team, "maya", i, "correct", data=data).json() == "REVIEW"
    assert balance(team) == (10, 10000)
    return i


def test_authority(team):
    i = pending(team)
    assert (
        decide(
            team, "ravi", i, "approve", data=lookup(team, i)["ex"]["data"]
        ).status_code
        == 422
    )
    result = decide(
        team, "ravi", i, "approve", limit_inr=900000, role="manager", actor="asha"
    )
    assert result.status_code == 403 and "gross limit" in result.text
    assert balance(team) == (10, 10000)
    assert len(lookup(team, i)["reviews"]) == 1
    assert decide(team, "asha", i, "approve").json() == "APPROVED"
    assert balance(team) == (5, 5000)
    assert decide(team, "asha", i, "approve").status_code == 409
    trace = team("asha", "GET", f"invoices/{i}/evidence").json()
    assert [e["actor"] for e in trace["prior_reviews"]] == ["maya", "asha"]
    assert trace["prior_reviews"][-1]["limit_inr"] == 1000000
    assert balance(team) == (5, 5000)


def test_independent_reviewer(team, store):
    i = submit(team, 7, user="asha")
    app.process(app.claim())
    assert not lookup(team, i)["can_sign"]
    for action in ("approve", "reject"):
        assert decide(team, "asha", i, action).status_code == 403
    assert (
        decide(team, "maya", i, "correct", data=lookup(team, i)["ex"]["data"]).json()
        == "REVIEW"
    )
    assert not lookup(team, i, user="maya")["can_sign"]
    assert decide(team, "maya", i, "approve").status_code == 403
    assert decide(team, "ravi", i, "reject").json() == "REJECTED"
    assert decide(team, "ravi", i, "reject").status_code == 409
    with store.begin() as c:
        assert c.execute(
            text(
                "select actor,action,result from review_actions where org='north' order by sequence_no"
            )
        ).all() == [("maya", "correct", "REVIEW"), ("ravi", "reject", "REJECTED")]
        assert not c.execute(text("select 1 from item_allocations")).first()


def test_correction_excludes_editor(team, store):
    i = submit(team, 7)
    app.process(app.claim())
    data = lookup(team, i)["ex"]["data"]
    data["items"][0].update(price="1000", net="5000")
    data.update(subtotal="5000", tax="900", total="5900")
    assert decide(team, "asha", i, "correct", data=data).json() == "REVIEW"
    assert decide(team, "asha", i, "approve").status_code == 403
    assert balance(team) == (10, 10000)
    assert lookup(team, i)["makers"] == ["maya", "asha"]
    with store.begin() as c:
        assert c.execute(text("select count(*) from item_allocations")).scalar() == 0


def test_no_auth_fallback(team, store, monkeypatch):
    with TestClient(app.app) as client:
        for value in ("", "no-such-user"):
            assert (
                client.get(
                    "/api/v1/overview", headers={"X-Workspace-Key": value}
                ).status_code
                == 401
            )
    monkeypatch.delenv("PROOFLINE_ACCESS_FILE")
    with pytest.raises(RuntimeError, match="Named companies"):
        app.init()


def test_invalid_directory(tmp_path, monkeypatch):
    path = tmp_path / "keys.json"
    demo_access.generate(path)
    monkeypatch.setenv("PROOFLINE_ACCESS_FILE", str(path))
    original = json.loads(path.read_text())
    for data in (
        [],
        [original[0], original[0]],
        [original[0], dict(original[1], key=original[0]["key"])],
        [dict(original[0], org="local")],
        [dict(original[0], role="demo")],
        [dict(original[0], key="short")],
    ):
        path.write_text(json.dumps(data))
        with pytest.raises(RuntimeError, match="Invalid workspace") as e:
            load_directory()
        assert original[0]["key"] not in str(e.value)


@pytest.mark.parametrize("full", [True, False])
def test_upgrade_without_spending_twice(store, full):
    """Recreate a pre-Alembic ledger in a private schema or in-memory engine."""
    from uuid import uuid4

    from sqlalchemy import create_engine

    engine = store if app.pg else create_engine("sqlite://")
    with engine.connect() as c:
        # This schema is never committed to the disposable PostgreSQL test store.
        with c.begin() as tx:
            if app.pg:
                schema = "old_" + uuid4().hex
                c.execute(text(f"create schema {schema}"))
                c.execute(text(f"set local search_path to {schema}"))
            else:
                app.lock(c)
            binary = "bytea" if app.pg else "blob"
            for ddl in (
                "settings(id int primary key,body text)",
                "procurement(ref int primary key,body text)",
                "jobs(id text primary key,request_key text unique,status text,created double precision,modified double precision,body text)",
                "cache(key_id text primary key,body text)",
                "outbox(id text primary key,body text,sent int default 0)",
                f"files(digest text primary key,raw {binary})",
            ):
                c.execute(text("create table " + ddl))
            line = dict(po="PO-707", sku="LAMP", qty_left="5", net_left="5000")
            if full:
                # 14 ordered, 4 consumed before onboarding, 5 posted since.
                line.update(
                    vendor_id="V007",
                    currency="INR",
                    quantity="14",
                    price="1000",
                    prior_qty="4",
                    prior_net="4000",
                )
            body = json.dumps(
                dict(
                    id="old",
                    status="APPROVED",
                    alloc=[dict(po="PO-707", sku="LAMP", qty="5", net="5000")],
                )
            )
            c.execute(
                text("insert into procurement values(0,:b)"), dict(b=json.dumps(line))
            )
            c.execute(
                text("insert into jobs values('old','same','APPROVED',1,2,:b)"),
                dict(b=body),
            )
            c.execute(text("insert into files values('test',:b)"), dict(b=b"%PDF-test"))
            c.execute(
                text("insert into settings values(1,:b)"),
                dict(b=json.dumps({"version": 3})),
            )
            c.execute(text("insert into outbox values('old','{}',1)"))
            c.execute(text("insert into cache values('digest','{}')"))
            for _ in range(2):
                storage.migrate(c)
                assert app.lines(c) == [line]
                summary = reconciliation.snapshot(c, "local")
                assert summary["status"] == "UNVERIFIED"
                (evidence,) = summary["lines"]
                shadow = c.execute(
                    text(
                        "select quantity,prior_qty,qty_left,net_left from po_lines where org='local' and po='PO-707' and sku='LAMP'"
                    )
                ).one()
                assert tuple(str(v) if v is not None else None for v in shadow) == (
                    ("14", "4", "5", "5000") if full else (None, None, "5", "5000")
                )
                assert evidence["parity"] == ("MATCH" if full else "INCOMPLETE")
                assert evidence["posted"] == {"qty": "5", "net": "5000"}
                assert c.execute(
                    text("select origin,qty,net from posting_receipts")
                ).all() == [("backfill", 5, 5000)]
                if full:
                    assert evidence["issues"] == ["UNCONFIRMED_LEGACY"]
                    assert (
                        evidence["expected"]
                        == evidence["recorded"]
                        == {"qty": "5", "net": "5000"}
                    )
                else:
                    assert evidence["expected"] == {"qty": None, "net": None}
                    assert evidence["issues"] == ["INCOMPLETE_LEGACY"]
                assert (
                    c.execute(text("select count(*) from po_openings")).scalar_one()
                    == 1
                )
                assert app.settings(c) == dict(version=3)
                assert app.read(c, "old")["submitted_by"] == "demo"
                assert c.execute(
                    text("select org,job,qty,net from item_allocations")
                ).all() == [("local", "old", 5, 5000)]
                assert c.execute(
                    text("select org,request_key,body from jobs")
                ).all() == [("local", "same", body)]
                assert (
                    bytes(c.execute(text("select raw from files")).scalar())
                    == b"%PDF-test"
                )
                assert c.execute(text("select sent from outbox")).scalar() == 1
                assert c.execute(text("select key_id from cache")).scalar() == "digest"
            if full:
                assert reconciliation.confirm(c, "local", [line], "demo", 3.0) == 1
                storage.migrate(c)
                assert reconciliation.snapshot(c, "local")["status"] == "BALANCED"
                assert app.lines(c) == [line]
                assert (
                    c.execute(
                        text("select count(*) from posting_receipts")
                    ).scalar_one()
                    == 1
                )
                # Re-upgrading must not use a subsequently modified balance as an opening.
                c.execute(
                    text("update procurement set body=:v"),
                    {"v": json.dumps(dict(line, net_left="6000"))},
                )
                storage.migrate(c)
                report = reconciliation.snapshot(c, "local")
                assert report["status"] == "DRIFT"
                assert report["lines"][0]["difference"]["net"] == "1000"
                assert app.lines(c)[0]["net_left"] == "6000"
            tx.rollback()
    if engine is not store:
        engine.dispose()


def test_old_decision_needs_new_evidence(team):
    i = submit(team, 7)
    app.process(app.claim())
    old = lookup(team, i)
    data = old["ex"]["data"]
    data["items"][0].update(price="1000", net="5000")
    data.update(subtotal="5000", tax="900", total="5900")
    assert decide(team, "maya", i, "correct", data=data).json() == "REVIEW"
    for revision in (None, old["review_revision"], True):
        assert decide(team, "asha", i, "approve", revision=revision).status_code == 409
    assert balance(team) == (10, 10000)
    assert decide(team, "asha", i, "approve").json() == "APPROVED"
    assert balance(team) == (5, 5000)


def test_no_shared_delivery(team, store, monkeypatch):
    monkeypatch.setenv("NOTIFY_URL", "http://localhost/disabled")
    with pytest.raises(RuntimeError, match="notification"):
        app.init()
    with pytest.raises(RuntimeError):
        app.dispatch("http://localhost/disabled")


def test_revision_and_duplicate_only_use_five_units(team, store):
    """Run the Mac 07 → 08 → 08 walk-through, with an independent rejection."""
    before = submit(team, 7)
    app.process(app.claim())
    assert decide(team, "ravi", before, "reject").json() == "REJECTED"
    assert balance(team) == (10, 10000)
    ids = []
    for expected in ("APPROVED", "REJECTED"):
        req = team(
            "maya", "POST", "invoices", files={"file": ("correction.pdf", raw(8))}
        )
        assert req.status_code == 202
        i = req.json()["id"]
        ids.append(i)
        app.process(app.claim())
        assert lookup(team, i)["status"] == expected
        assert balance(team) == (5, 5000)
        assert balance(team, "south") == (10, 10000)
    assert len(set(ids)) == 2
    with store.begin() as c:
        assert c.execute(
            text("select org,job,qty,net from item_allocations")
        ).all() == [("north", ids[0], 5, 5000)]


def test_identical_refs_proved_separately(team, store):
    # Same ref and invoice bytes in both workspaces. A disagreement on the
    # northern opening must never block, hide, or consume the southern claim.
    one = submit(team, 1)
    two = submit(team, 1, "south")
    with store.begin() as c:
        c.execute(
            text("update po_openings set price=49999 where ref=0 and org='north'")
        )
    for _ in range(2):
        app.process(app.claim())
    assert lookup(team, one)["status"] == "REVIEW"
    assert lookup(team, two, org="south")["status"] == "APPROVED"
    with store.connect() as c:
        assert c.execute(text("select org,ref from posting_receipts")).all() == [
            ("south", 0)
        ]
        assert reconciliation.snapshot(c, "north")["status"] == "DRIFT"
        assert reconciliation.snapshot(c, "south")["status"] == "BALANCED"


def test_split_uses_only_own_register(team, store):
    from ledger_factory import split_invoice

    with store.begin() as c:
        c.execute(
            text("delete from procurement where org='north' and body like '%PO-102%'")
        )
    for company, expected in (("north", "REVIEW"), ("south", "APPROVED")):
        res = team(
            "maya",
            "POST",
            "invoices",
            company,
            files={"file": ("split.pdf", split_invoice())},
        )
        assert res.status_code == 202
        app.process(app.claim())
        job = lookup(team, res.json()["id"], org=company)
        assert job["status"] == expected
    with store.begin() as c:
        assert c.execute(
            text("select org,po from item_allocations order by po")
        ).all() == [("south", "PO-101"), ("south", "PO-102")]


def test_email_scope(team):
    def post(org):
        result = team(
            "maya",
            "POST",
            "intake/email",
            org,
            data={"message_id": "shared", "attachment_ids": ["slot"]},
            files={"files": ("bill.pdf", raw(1))},
        )
        assert result.status_code == 202, result.text
        return result.json()["results"][0]

    a, b = post("north"), post("south")
    assert a["receipt"] == b["receipt"] == "ACCEPTED" and a["id"] != b["id"]
    assert post("north")["id"] == a["id"] and post("south")["id"] == b["id"]
    for _ in range(2):
        app.process(app.claim())
    assert app.claim() is None
    assert (
        lookup(team, a["id"])["status"]
        == lookup(team, b["id"], org="south")["status"]
        == "APPROVED"
    )
    assert team("maya", "GET", "invoices/" + a["id"], "south").status_code == 404


def test_frequency_scope(team, store, monkeypatch):
    from types import SimpleNamespace

    from ledger_factory import pdf

    def add(number, days, org="north"):
        when = 1_800_000_000 - days * 86400
        with monkeypatch.context() as patch:
            patch.setattr(app, "time", SimpleNamespace(time=lambda: when))
            blob = pdf(
                v="V006",
                no=number,
                po="PO-606",
                items=["BOX | Shipping box | 1 | 100 | 100"],
                net=100,
            )
            result = team(
                "maya", "POST", "invoices", org, files={"file": ("box.pdf", blob)}
            )
            assert result.status_code == 202
            app.process(app.claim())
            row = lookup(team, result.json()["id"], org=org)
            assert row["status"] == "APPROVED", row["reason"]
            return row

    for k in range(8):
        add(f"HIST-{k}", 8 + 7 * k)
    for k in [2, 1]:
        add(f"RECENT-{k}", k)
    one = add("NEW", 0)
    other = add("NEW", 0, "south")
    assert one["frequency"]["flagged"] and not other["frequency"]["flagged"]
    assert other["frequency"]["baseline"] == 0
    assert "Unusual invoice frequency" in one["alerts"]
    assert one["priority"] > other["priority"]
    assert one["checks"][-1]["rule"] == "R30"
    assert all(check["ok"] for check in one["checks"])
    assert len(one["alloc"]) == 1
    assert lookup(team, one["id"])["frequency"] == one["frequency"]


def test_queue_tenant_totals(team, monkeypatch):
    from datetime import datetime, timezone

    import operations

    monkeypatch.setattr(
        operations,
        "now",
        lambda: datetime(2026, 12, 22, 18, 29, 59, tzinfo=timezone.utc),
    )
    job = submit(team, 7)
    app.process(app.claim())
    detail = lookup(team, job)
    assert detail["status"] == "REVIEW"
    north = team("maya", "GET", "overview").json()
    south = team("maya", "GET", "overview", "south").json()
    assert north["operations"]["order"] == [job]
    assert north["operations"]["active_by_currency"] == {
        "INR": detail["terms"]["potential"]
    }
    assert north["jobs"][0]["review_clock"] == detail["review_clock"]
    assert (
        south["operations"]["order"] == []
        and south["operations"]["active_by_currency"] == {}
    )


def test_workflow_and_scheduled_effects_do_not_cross_companies(team, store):
    job = submit(team, 7)
    app.process(app.claim())
    url = f"invoices/{job}/workflow"
    assert team("maya", "GET", url, "south").status_code == 404
    cursor = team("maya", "GET", url)
    assert cursor.status_code == 200 and cursor.json()[-1]["stage"] == "wait"
    assert "snapshot" not in cursor.text
    assert (
        team("maya", "POST", "automation/tick").json()["created"]["notification"] == 1
    )
    assert team("maya", "GET", "automation/receipts").status_code == 403
    assert team("maya", "POST", "automation/redrive").status_code == 403
    assert (
        team("asha", "GET", "automation/receipts?category=notification", "south").json()
        == []
    )
    assert (
        len(team("asha", "GET", "automation/receipts?category=notification").json())
        == 1
    )
