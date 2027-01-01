"""A partial import must never refresh prior availability or previously posted lines."""

import csv
import io
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from ledger_factory import header, rows
from openpyxl import Workbook
from test_core import process
from test_ledger import ledger, shadow
from test_reconciliation import report

import app
from comparison.harbor.__main__ import BUNDLE
from register_input import read_register, validated_register


def extra(po="TEST-PO-201"):
    row = list(rows[0])
    row[header.index("po")] = po
    return row


def upload(records, kind="csv", *, key=""):
    data = [header, *records]
    if kind == "xlsx":
        book = Workbook()
        for r in data:
            book.active.append(r)
        buf = io.BytesIO()
        book.save(buf)
        raw = buf.getvalue()
    else:
        stream = io.StringIO()
        csv.writer(stream).writerows(data)
        raw = stream.getvalue().encode()
    return TestClient(app.app).post(
        "/api/v1/procurement/append",
        headers={"X-Manager-Key": key},
        files={"file": ("orders." + kind, raw)},
    )


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_append_preserves_postings_and_retry(store, kind):
    assert process(1)["status"] == "APPROVED"
    before = ledger(store)
    response = upload([rows[0], extra()], kind)
    assert response.json() == {"added": 1, "unchanged": 1}
    assert upload([extra()], kind).json() == {"added": 0, "unchanged": 1}
    after = ledger(store)
    assert after == shadow(store)
    assert len(after) == len(before) + 1
    assert before.items() <= after.items()
    assert report(store)["status"] == "BALANCED"
    with store.begin() as c, pytest.raises(ValueError):
        app.register(c, [extra()])


@pytest.mark.parametrize("bad", ["quantity", "vendor", "sku"])
def test_conflict_rejects_whole_batch(store, bad):
    saved = ledger(store)
    conflict = list(rows[0])
    conflict[header.index(bad)] = "12" if bad == "quantity" else "Conflicting"
    assert upload([extra(), conflict]).status_code == 422
    assert ledger(store) == shadow(store) == saved
    assert report(store)["status"] == "BALANCED"


def test_append_role_and_retries(store, monkeypatch):
    monkeypatch.setenv("MANAGER_KEY", "test-only")
    assert upload([extra()]).status_code == 403
    with ThreadPoolExecutor(2) as workers:
        added = list(
            workers.map(
                lambda _: upload([extra()], key="test-only").json()["added"], range(2)
            )
        )
    assert sorted(added) == [0, 1]
    assert report(store)["status"] == "BALANCED"


def test_new_multiline_order_and_rollback(store, monkeypatch):
    other = extra()
    other[header.index("sku")] = "OTHER"
    before = ledger(store)
    original = app.po_lines.project

    def fail(*args):
        original(*args)
        raise ValueError("Roll back")

    with monkeypatch.context() as m:
        m.setattr(app.po_lines, "project", fail)
        assert upload([other, extra()]).status_code == 422
    assert ledger(store) == shadow(store) == before
    assert upload([other, extra()]).json()["added"] == 2
    assert report(store)["status"] == "BALANCED"


@pytest.mark.parametrize("store", ["dock"], indirect=True)
def test_harbor_orders_keep_dock_register(store):
    # Adding the missing supplier register is separate from any model replay.
    from zipfile import ZipFile

    with ZipFile(BUNDLE) as packet:
        contents = list(
            csv.reader(io.StringIO(packet.read("orders.csv").decode("utf-8-sig")))
        )
    assert contents[0] == header
    previous = ledger(store)
    assert len(previous)
    result = upload(contents[1:])
    assert result.json()["added"] == 48
    assert upload(contents[1:]).json()["added"] == 0
    assert previous.items() <= ledger(store).items()
    assert report(store)["status"] == "BALANCED"


def test_register_reader_preserves_bom_identifiers_and_rejects_formula_prices():
    stream = io.StringIO()
    row = extra("000123")
    csv.writer(stream).writerows([header, row])
    columns, records = read_register(
        io.BytesIO(stream.getvalue().encode("utf-8-sig")), "po.csv"
    )
    assert validated_register(records, columns)[0]["po"] == "000123"
    book = Workbook()
    book.active.append(header)
    row[header.index("price")] = "=20+5"
    book.active.append(row)
    data = io.BytesIO()
    book.save(data)
    book.close()
    data.seek(0)
    columns, records = read_register(data, "po.XLSX")
    assert records[0][header.index("price")] == "=20+5"
    with pytest.raises(ValueError):
        validated_register(records, columns)
