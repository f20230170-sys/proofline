"""Synthetic supplier corroboration and cross-order posting through the real worker."""

import csv
import io
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException, UploadFile
from openpyxl import Workbook
from test_ledger import ledger, run

import app
from generate import header, pdf, rows, split_invoice

TAX = "SYN-IN-1010"


def book():
    return [[*r, TAX if r[0] == "V001" else ""] for r in rows]


def upload(data, kind="csv", columns=None):
    values = [columns or [*header, "tax_id"], *data]
    if kind == "xlsx":
        wb = Workbook()
        for row in values:
            wb.active.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
    else:
        body = io.StringIO()
        csv.writer(body).writerows(values)
        buf = io.BytesIO(body.getvalue().encode())
    return app.import_sheet(UploadFile(file=buf, filename="register." + kind))


def check(job, code):
    return next(c for c in job["checks"] if c.get("rule") == code)


def no_spend(store, before, job):
    assert job["status"] == "REVIEW" and not job["alloc"]
    assert ledger(store) == before
    with store.begin() as c:
        assert (
            app.sql(
                c,
                "select count(*) from item_allocations where org=:org and job=:id",
                id=job["id"],
            ).scalar()
            == 0
        )


def test_vendor_abbreviation(store):
    before = ledger(store)
    # Name similarity, PO and the product together cannot replace independent identity.
    for n, vendor, name in [
        ("NO-ID", "", "Dell Tech"),
        ("WRONG-ID", "V002", "Dell Tech"),
        ("NEAR", "V001", "Dell Technics"),
        ("UNRELATED", "V001", "Orbit Stationery"),
    ]:
        job = run(pdf(no=n, v=vendor, vendor_name=name))
        no_spend(store, before, job)
        assert not check(job, "R05")["ok"]
    ok = run(
        pdf(
            vendor_name="Dell Tech",
            no="SHORT",
            items=("LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000",),
            net=50000,
        )
    )
    assert ok["status"] == "APPROVED" and ok["vendor_key"] == "V001"
    assert "abbreviat" in check(ok, "R06")["detail"].lower()
    replay = run(
        pdf(
            no="SHORT",
            items=("LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000",),
            net=50000,
        )
    )
    assert replay["status"] == "REJECTED" and not replay["alloc"]
    assert ledger(store)["PO-101", "LAT5440"] == (5, 250000)


def test_name_collision(store):
    other = rows[0].copy()
    other[:2] = ["V099", "Dell Technical"]
    other[3] = "PO-999"
    with store.begin() as c:
        app.register(c, [*rows, other])
    before = ledger(store)
    held = run(pdf(vendor_name="Dell Tech"))
    no_spend(store, before, held)
    assert "ambiguous" in held["reason"].lower()


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_tax_conflict(store, kind):
    assert upload(book(), kind) == len(rows)
    before = ledger(store)
    job = run(pdf(extra="Vendor tax ID: SYN-IN-7777"))
    no_spend(store, before, job)
    assert job["ex"]["sources"]["tax_id"]["raw"] == "SYN-IN-7777"
    hold = check(job, "R06")
    assert not hold["ok"] and hold["blocking"] and "tax" in hold["detail"].lower()
    assert "SYN-IN-7777" not in job["reason"] and TAX not in job["reason"]
    for action in ["correct", "approve"]:
        assert (
            app.review(
                job["id"],
                action,
                {"note": "Rechecked PDF", "data": dict(job["ex"]["data"], tax_id=TAX)},
            )
            == "REVIEW"
        )
        no_spend(store, before, app.detail(job["id"]))


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_tax_match_and_legacy(store, kind):
    assert upload(rows, kind, header) == len(rows)
    old = ledger(store)
    assert upload(book(), kind) == len(rows)
    assert ledger(store) == old
    job = run(pdf(v="", vendor_name="Dell Tech", extra="GSTIN: syn-in-1010"))
    assert job["status"] == "APPROVED" and job["vendor_key"] == "V001"
    assert job["ex"]["data"]["tax_id"] == "syn-in-1010"
    assert check(job, "R06")["ok"] and job["ex"]["sources"]["tax_id"]["page"] == 1
    with pytest.raises(HTTPException) as exc:
        upload(rows, kind, header)
    assert exc.value.status_code == 422


@pytest.mark.parametrize(
    "fault", ["same-vendor", "other-vendor", "punctuation", "formula", "partial"]
)
def test_inconsistent_tax_register_is_atomic(store, fault):
    registry = book()
    if fault == "other-vendor":
        registry[2][-1] = TAX.lower()
    elif fault == "same-vendor":
        registry[1][-1] = "SIM-ID-222"
    elif fault == "partial":
        registry[1][-1] = ""
    else:
        registry[0][-1] = registry[1][-1] = {
            "punctuation": "SYN-##-111",
            "formula": "=4+5",
        }[fault]
    with store.begin() as c:
        before = app.lines(c)
    with pytest.raises(HTTPException) as exc:
        upload(registry, "xlsx" if fault == "formula" else "csv")
    assert exc.value.status_code == 422
    with store.begin() as c:
        assert app.lines(c) == before


def test_legacy_unverifiable_tax_id(store):
    before = ledger(store)
    result = run(pdf(extra="Supplier tax ID: " + TAX))
    no_spend(store, before, result)
    assert not check(result, "R06")["ok"]
    # A legacy sheet is not a mandate to ignore a tax claim.
    assert run(pdf(no="OLD", extra=""))["status"] == "APPROVED"


def test_conflicting_tax_labels(store):
    upload(book())
    before = ledger(store)
    job = run(pdf(extra="Vendor tax ID: " + TAX + "\nGSTIN: SYN-IN-9999"))
    no_spend(store, before, job)
    assert any(h["rule"] == "R06" for h in job["ex"]["holds"])


def split(no="MULTI-1", **kwargs):
    return split_invoice(no=no, **kwargs)


def allocations(store):
    with store.begin() as c:
        return app.allrows(
            c,
            "select po,sku,qty,net from item_allocations where org=:org order by po,sku",
        )


def test_multi_po_atomic(store):
    before = ledger(store)
    job = run(split(reverse=True))
    assert job["status"] == "APPROVED", job["reason"]
    assert job["po"] == "PO-101, PO-102"
    assert job["ex"]["sources"]["items.0.po"]["raw"] == "PO-102"
    assert [(a["po"], a["sku"]) for a in allocations(store)] == [
        ("PO-101", "LAT5440"),
        ("PO-102", "LAT5430"),
    ]
    after = ledger(store)
    assert after["PO-101", "LAT5440"] == (5, 250000) and after["PO-102", "LAT5430"] == (
        9,
        450000,
    )
    assert all(
        after[k] == v for k, v in before.items() if k[0] not in {"PO-101", "PO-102"}
    )
    assert {c["po"] for c in job["checks"] if c.get("rule") == "R23"} == {
        "PO-101",
        "PO-102",
    }
    replay = run(split())
    assert replay["status"] == "REJECTED" and not replay["alloc"]
    assert len(allocations(store)) == 2 and ledger(store) == after


@pytest.mark.parametrize(
    "reason",
    [
        "closed",
        "foreign",
        "missing",
        "ambiguous",
        "overdraw",
        "currency",
        "duplicate-line",
        "wrong-sku",
    ],
)
def test_split_hold(store, reason):
    data = [r.copy() for r in rows]
    kw = {}
    if reason == "closed":
        data[1][header.index("po_status")] = "Closed"
    elif reason == "currency":
        data[1][header.index("currency")] = "USD"
    elif reason == "duplicate-line":
        kw["second"] = "PO-101"
    elif reason == "wrong-sku":
        data[1][header.index("sku")] = "UNKNOWN"
    elif reason == "overdraw":
        kw["qty"] = 11
    elif reason == "missing":
        kw["second"] = " "
    elif reason == "ambiguous":
        kw["header_po"] = "PO-101"
    else:
        kw.update(header_po="PO-101, PO-202", second="PO-202")
    with store.begin() as c:
        app.register(c, data)
    before = ledger(store)
    job = run(split(**kw))
    no_spend(store, before, job)
    if reason == "foreign":
        assert any(c.get("rule") == "R12" and not c["ok"] for c in job["checks"])
    assert not allocations(store)
    assert (
        app.review(job["id"], "approve", {"note": "Recheck all balances"}) == "REVIEW"
    )
    assert ledger(store) == before


def test_same_sku_across_orders(store):
    other = rows[0].copy()
    other[header.index("po")] = "PO-109"
    with store.begin() as c:
        app.register(c, [*rows, other])
    doc = pdf(
        po="",
        line_orders=True,
        items=[
            f"{po} | LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000"
            for po in ("PO-109", "PO-101")
        ],
        net=100000,
    )
    assert run(doc)["status"] == "APPROVED"
    assert len(allocations(store)) == 2
    assert (
        ledger(store)["PO-101", "LAT5440"]
        == ledger(store)["PO-109", "LAT5440"]
        == (5, 250000)
    )


def test_split_rollback_on_second_post(store, monkeypatch):
    before = ledger(store)
    execute = app.sql
    writes = []

    def fail(c, q, **args):
        if q.startswith("insert into item_allocations"):
            writes.append(args["po"])
            if len(writes) == 2:
                raise ConnectionError("Synthetic second posting failure")
        return execute(c, q, **args)

    with monkeypatch.context() as patch:
        patch.setattr(app, "sql", fail)
        job = run(split(reverse=True))
    assert job["status"] == "FAILED" and writes == ["PO-101", "PO-102"]
    assert ledger(store) == before and not allocations(store)
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox where org=:org").scalar() == 0
    app.reprocess(job["id"])
    app.process(app.claim())
    assert (
        app.detail(job["id"])["status"] == "APPROVED" and len(allocations(store)) == 2
    )


def test_split_race(store):
    ids = [
        app.submit(split(no=f"RACE-X{n}", qty=6, reverse=bool(n)), "race.pdf")
        for n in (0, 1)
    ]
    claims = [app.claim(), app.claim()]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(app.process, claims))
    results = [app.detail(i) for i in ids]
    assert sorted(r["status"] for r in results) == ["APPROVED", "REVIEW"]
    assert len(allocations(store)) == 2 and ledger(store)["PO-102", "LAT5430"] == (
        4,
        200000,
    )
    assert ledger(store)["PO-101", "LAT5440"] == (5, 250000)


def test_split_source_cannot_be_redirected(store):
    other = rows[1].copy()
    other[header.index("po")] = "PO-109"
    with store.begin() as c:
        app.register(c, [*rows, other])
    before = ledger(store)
    job = run(split(header_po="PO-101"))
    no_spend(store, before, job)
    edited = job["ex"]["data"]
    edited["po"] = "PO-101, PO-109"
    edited["items"][1]["po"] = "PO-109"
    app.review(
        job["id"],
        "approve",
        {"note": "Move line to another open order", "data": edited},
    )
    no_spend(store, before, app.detail(job["id"]))


def test_split_header_cannot_be_collapsed(store):
    before = ledger(store)
    job = run(pdf(po="PO-101, PO-102"))
    no_spend(store, before, job)
    app.review(
        job["id"],
        "approve",
        {"note": "Select just one order", "data": dict(job["ex"]["data"], po="PO-101")},
    )
    no_spend(store, before, app.detail(job["id"]))


def test_split_no_cross_subsidy(store):
    data = [r.copy() for r in rows]
    data[1][header.index("prior_net")] = 451000
    with store.begin() as c:
        app.register(c, data)
    before = ledger(store)
    job = run(split())
    no_spend(store, before, job)
    failed = {c["po"] for c in job["checks"] if c.get("rule") == "R23" and not c["ok"]}
    assert failed == {"PO-102"}


def test_unconfirmed_ocr_code_cannot_support_abbreviation(store):
    from supplier import resolve

    data = dict(name="Dell Tech", vendor="V001")
    ex = dict(data=data, sources={"vendor": {"method": "OCR", "raw": "VO01"}})
    with store.begin() as c:
        assert not resolve(ex, app.lines(c)).valid


def test_procurement_demo_files(store, monkeypatch, tmp_path):
    import generate

    monkeypatch.setattr(generate, "root", tmp_path / "samples")
    folder = generate.procurement_demo()
    with (folder / "register.csv").open(newline="") as f:
        columns, *entries = list(csv.reader(f))
    assert upload(entries, columns=columns) == len(rows)
    before = ledger(store)
    conflict = run((folder / "conflict.pdf").read_bytes())
    no_spend(store, before, conflict)
    assert check(conflict, "R06")["blocking"]
    ok = run((folder / "split.pdf").read_bytes())
    assert ok["status"] == "APPROVED" and len(allocations(store)) == 2
    assert ok["ex"]["data"]["total"] == "118000.00"
    assert sum(int(a["net"]) for a in allocations(store)) == 100000


def test_reviewer_cannot_invent_line_order_assignment(store):
    before = ledger(store)
    doc = pdf(
        po="",
        day="",
        items=(
            "LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000",
            "LAT5430 | Latitude 5430 Notebook | 1 | 50000 | 50000",
        ),
        net=100000,
    )
    job = run(doc)
    no_spend(store, before, job)
    data = job["ex"]["data"]
    data["date"] = "2026-12-12"
    for line, order in zip(data["items"], ["PO-101", "PO-102"], strict=True):
        line["po"] = order
    app.review(
        job["id"], "approve", {"note": "Distribute against open orders", "data": data}
    )
    no_spend(store, before, app.detail(job["id"]))


@pytest.mark.parametrize("code", ["", "V002"])
def test_reviewer_cannot_supply_corroboration(store, code):
    before = ledger(store)
    job = run(pdf(v=code, vendor_name="Dell Tech"))
    no_spend(store, before, job)
    amended = dict(job["ex"]["data"], name=rows[0][1], vendor=rows[0][0])
    app.review(job["id"], "approve", {"note": "Expand name from PO", "data": amended})
    no_spend(store, before, app.detail(job["id"]))
