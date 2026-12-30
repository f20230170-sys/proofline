"""Normal synthetic intake on the new register. No expected labels reach submission."""

import csv
import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pymupdf
import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

import app
from comparison.report import suite
from generate import root


def submit(file):
    job = app.sample(file)["id"]
    app.process(app.claim())
    return app.detail(job)


def test_snapshot():
    import json

    from comparison.dock.__main__ import compact

    folder = root.parent / "comparison" / "dock"
    report = json.loads((folder / "measured.json").read_text())
    visible = json.loads((root.parent / "web/src/data/dock.json").read_text())
    assert compact(report) == visible
    for run in report["runs"]:
        cases = run["cases"]
        assert run["correct"] == sum(c["actual"] == c["expected"] for c in cases)
        assert run["falseApprovals"] == sum(
            c["actual"] == "APPROVED" and c["expected"] != "APPROVED" for c in cases
        )
        assert run["calls"] == sum(c["calls"] for c in cases)
        assert all(0 <= c["calls"] <= 1 for c in cases)


def test_pack():
    with (root / "faces.csv").open() as stream:
        faces = list(csv.DictReader(stream))
    assert len(faces) == 60
    for key in ("file", "face", "layout", "sha256"):
        assert len({x[key] for x in faces}) == 60
    assert {x["file"] for x in faces} == {p.name for p in root.rglob("*.pdf")}
    for face in faces:
        pdf = next(root.rglob(face["file"]))
        assert hashlib.sha256(pdf.read_bytes()).hexdigest() == face["sha256"]
        with pymupdf.open(pdf) as doc:
            assert bool("".join(p.get_text() for p in doc).strip()) == (
                face["mode"] == "text"
            )
    workbook = load_workbook(root / "procurement.xlsx", read_only=True)
    with (root / "procurement.csv").open() as stream:
        assert [list(map(str, row)) for row in workbook.active.values] == list(
            csv.reader(stream)
        )
    workbook.close()


@pytest.mark.parametrize("store", ["dock"], indirect=True)
def test_dock(store):
    page = app.overview(True)
    files = page["samples"] + [x["file"] for x in page["guides"]]
    _, labels, hashes = suite("dock")
    assert len(files) == 60 and len(page["guides"]) == 44
    for fn in (app.sample, app.guided_document):
        with pytest.raises(HTTPException) as error:
            fn("../AGENTS.md")
        assert error.value.status_code == 404
    counts = Counter()
    rules = set()
    for i, (name, gold, sha) in enumerate(zip(files, labels, hashes, strict=True), 1):
        row = submit(name)
        assert row["digest"] == sha
        actual = row["status"]
        counts[actual] += 1
        if i in (9, 43, 44, 45, 46, 47):
            assert row["ex"]["pages"][0]["method"] == "OCR"
        if i in (9, 44, 45, 46) and actual == "REVIEW":
            # Other builds may hold a clean scan. Never reduce the confidence floor.
            assert any(c["rule"] == "R01" and not c["ok"] for c in row["checks"])
        else:
            assert actual == gold["decision"], (name, row["reason"])
        if actual != "APPROVED":
            assert not row["alloc"]
        else:
            assert row["alloc"]
            assert any(c["rule"] == "R30" and c["ok"] for c in row["checks"])
        rules.update(c["rule"] for c in row["checks"])
    assert counts["REJECTED"] == 5 and counts["APPROVED"] + counts["REVIEW"] == 55
    assert rules == {f"R{i:02}" for i in range(1, 31)}
    again = submit(files[0])
    assert again["status"] == "REJECTED" and not again["alloc"]
    assert any(c["rule"] == "R07" and not c["ok"] for c in again["checks"])
    assert next(x for x in app.overview(True)["jobs"] if x["id"] == again["id"])[
        "cached"
    ]


@pytest.mark.parametrize("store", ["dock"], indirect=True)
def test_competing_claims(store):
    # Independent schedule: six available, seven requested, no pre-approval.
    ids = [
        app.sample(name)["id"]
        for name in ("01-closing-delivery.pdf", "11-exhausted-balance.pdf")
    ]
    claims = [app.claim(), app.claim()]
    with ThreadPoolExecutor(2) as workers:
        list(workers.map(app.process, claims))
    results = [app.detail(j) for j in ids]
    assert sorted(r["status"] for r in results) == ["APPROVED", "REVIEW"]
    posted = sum(int(a["qty"]) for r in results for a in r["alloc"])
    assert posted in (1, 6)
    with store.begin() as c:
        assert (
            int(next(r for r in app.lines(c) if r["po"] == "PO-8101")["qty_left"])
            == 6 - posted
        )
