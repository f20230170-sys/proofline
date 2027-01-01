"""Development examples only. Rendered independently of the numbered PDF suite."""

import subprocess
from decimal import Decimal

import cv2
import numpy as np
import pymupdf as fitz
import pytest
from test_intake import join, send
from test_ledger import ledger

import app
import extract
import page_reader
from invoice_layout import amount


def form(
    *,
    moved=False,
    number="AZ-428",
    total="354000.00",
    date="2026-12-17",
    extra="",
    item="LAT5440 | Latitude 5440 Notebook | 6 | 50000.00 | 300000.00",
    subtotal="300000.00",
    tax="54000.00",
):
    """A second authoring engine, independent positions and a labelled truth table."""
    with fitz.open() as doc:
        page = doc.new_page(width=680, height=806)

        def write(y, line, x=42):
            page.insert_text((x, y), line, fontsize=14, fontname="cour")

        write(46, "INVOICE")
        write(83, "Supplier ID: V001" if moved else "Vendor ID: V001")
        write(
            109, "Supplier: Dell Technologies" if moved else "Vendor: Dell Technologies"
        )
        write(135, ("Invoice reference: " if moved else "Invoice No: ") + number)
        if date:
            write(161, ("Issued: " if moved else "Invoice Date: ") + date)
        write(187, "Purchase order: PO-101" if moved else "PO: PO-101")
        write(213, "Currency: INR")
        if moved:
            # Do not assume first column is SKU or last column is amount.
            write(280, "Qty | Description | SKU | Line net | Unit price")
            write(307, "6 | Latitude 5440 Notebook | LAT5440 | 3,00,000 | 50,000")
            write(382, "GST rate: 18%")
            write(410, "GST amount: " + tax)
            write(446, "Net amount: " + subtotal)
            write(482, "Grand total: " + total)
        else:
            write(240, "SUPPLIER / BILLING")
            write(280, "SKU / DESCRIPTION / QUANTITY / UNIT PRICE / NET")
            write(307, "Item: " + item)
            write(382, "Tax rate: 18%")
            write(410, "Tax: " + tax)
            write(446, "Subtotal: " + subtotal)
            write(482, "Total: " + total)
        if extra:
            write(540, extra)
        return doc.tobytes()


def scan(turn=0, blur=0):
    """Burn the orientation and local damage into pixels; no rotation metadata."""
    with fitz.open(stream=form(), filetype="pdf") as original:
        pix = original[0].get_pixmap(matrix=fitz.Matrix(3, 3), colorspace=fitz.csGRAY)
        img = (
            np.frombuffer(pix.samples, dtype=np.uint8)
            .reshape(pix.height, pix.width)
            .copy()
        )
    for x, y in [(135, 135), (93, 482)]:
        if blur:
            region = img[3 * (y - 16) : 3 * (y + 6), 3 * x : 3 * (x + 132)]
            region[:] = cv2.GaussianBlur(region, (0, 0), blur)
    img = np.rot90(img, k=turn // 90)
    with fitz.open() as doc:
        p = doc.new_page(width=img.shape[1] / 3, height=img.shape[0] / 3)
        p.insert_image(p.rect, stream=cv2.imencode(".png", img)[1].tobytes())
        assert not p.get_text() and not p.rotation
        return doc.tobytes()


def unchanged(db, before, result):
    assert result["status"] == "REVIEW" and not result["alloc"]
    assert ledger(db) == before
    with db.begin() as c:
        assert app.sql(c, "select count(*) from item_allocations").scalar() == 0


@pytest.mark.parametrize(
    ("dpi", "rotation", "coverage", "expected"),
    [
        (144, 0, 1, 288),
        (144, 90, 1, 288),
        (216, 0, 1, 216),
        (144, 0, 0.75, 216),
        (72, 0, 1, 216),
    ],
)
def test_scan_scale(dpi, rotation, coverage, expected):
    # A partial-page graphic must not determine the resolution of the page.
    with fitz.open() as doc:
        page = doc.new_page(width=144, height=216)
        raster = np.full((3 * dpi, 2 * dpi), 255, dtype=np.uint8)
        raster[20:40, 20:30] = 0
        page.insert_image(
            fitz.Rect(0, 0, coverage * 144, coverage * 216),
            stream=cv2.imencode(".png", raster)[1].tobytes(),
        )
        page.set_rotation(rotation)
        img, enlarged = page_reader.tesseract_raster(page)
        assert enlarged == (expected == 288)
        dims = (expected * 3, expected * 2)
        assert img.shape == (dims[::-1] if rotation else dims)
        assert img.dtype == np.uint8 and img.min() == 0


def test_scan_binary_does_not_hide_blur(monkeypatch):
    # A local blur must still hold even when the thresholded glyph looks sharp.
    img = np.full((96, 96), 255, dtype=np.uint8)
    img[24:72, 36:60] = 35
    gray = cv2.GaussianBlur(img, (0, 0), 5)
    saved = gray.copy()

    def confident(*args, **kw):
        sent = cv2.imdecode(np.frombuffer(kw["input"], np.uint8), cv2.IMREAD_GRAYSCALE)
        assert set(np.unique(sent)) == {0, 255}
        return subprocess.CompletedProcess(
            args, 0, b"5\t1\t1\t1\t1\t1\t14\t14\t68\t68\t99.9\t1234\n"
        )

    monkeypatch.setattr(page_reader.subprocess, "run", confident)
    [row] = page_reader.ocr_rows(gray, 0, 3, True)
    assert np.array_equal(gray, saved)
    assert row["words"][0][-1] is True


@pytest.mark.parametrize(("word", "score"), [("VO06", 46.69), ("V006", 46.86)])
def test_low_confidence_vendor_scan(store, monkeypatch, word, score):
    # Replay the Mac word observation, not a mocked financial decision.
    # A plausible O/0 correction and an exact PO must not release this hold.
    from test_core import raw

    body = raw(9)
    pages, images = extract.read_pdf(body)
    for row in pages[0]["_rows"]:
        if row["line"].startswith("Vendor ID:"):
            start, end, box, _, _ = row["words"][-1]
            assert end - start == 4
            row["line"] = row["line"][:start] + word
            row["words"][-1] = (start, end, box, score, False)
            break
    else:
        pytest.fail("missing vendor evidence")
    monkeypatch.setattr(extract, "read_pdf", lambda _: (pages, images))
    before = ledger(store)
    job = send(body)
    unchanged(store, before, job)
    src = job["ex"]["sources"]["vendor"]
    assert (src["raw"], src["value"], src["confidence"]) == (word, "V006", score)
    assert "Vendor ID" in job["reason"] and "low word confidence" in job["reason"]
    assert not job["ex"]["calls"]


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_raster_turns(store, turn):
    original = scan(turn)
    job = send(original)
    ex = job["ex"]
    page = ex["pages"][0]
    assert page["method"] == "OCR" and page["rotation"] == turn
    assert page["route"] == "tesseract-tsv" and page["attempts"] <= 4
    assert ex["data"]["number"] == "AZ-428"
    assert ex["data"]["total"] == "354000.00"
    for k in ("number", "total", "items.0.net"):
        src = ex["sources"][k]
        assert src["page"] == 1 and src["method"] == "OCR"
        assert 0 <= src["confidence"] <= 100
        left, top, right, bottom = src["box"]
        assert 0 <= left < right <= 1 and 0 <= top < bottom <= 1
    # Map the box back to the actual submitted raster, not the upright OCR canvas.
    with fitz.open(stream=original, filetype="pdf") as doc:
        p = doc[0]
        rect = fitz.Rect(ex["sources"]["total"]["box"])
        box = fitz.Rect(
            rect.x0 * p.rect.width,
            rect.y0 * p.rect.height,
            rect.x1 * p.rect.width,
            rect.y1 * p.rect.height,
        )
        pix = p.get_pixmap(clip=box, colorspace=fitz.csGRAY)
        assert min(pix.samples) < 100
    if turn == 90:
        # The preview, not just the transcript, must highlight the submitted pixels.
        image = app.preview(job["id"], 1, "total").body
        preview = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
        height, width = preview.shape[:2]
        left, top, right, bottom = ex["sources"]["total"]["box"]
        clip = preview[
            int(top * height) : int(bottom * height),
            int(left * width) : int(right * width),
        ]
        assert np.any(clip[:, :, 2].astype(int) - clip[:, :, 0] > 35)
        assert image != app.preview(job["id"], 1).body
    if job["status"] != "APPROVED":
        assert "OCR" in job["reason"] and not job["alloc"]


@pytest.mark.parametrize("severity", [0, 2.25, 6])
def test_scan_quality(store, severity):
    before = ledger(store)
    source = scan(blur=severity)
    job = send(source)
    ex = job["ex"]
    if not severity:
        assert ex["data"]["total"] == "354000.00" and ex["data"]["number"] == "AZ-428"
        assert ex["pages"][0]["warnings"] == []
        assert job["status"] == "APPROVED"
        return
    unchanged(store, before, job)
    assert ex["pages"][0]["warnings"] and "OCR" in job["reason"]
    assert "amount" in job["reason"].lower() or "total" in job["reason"].lower()
    assert "number" in job["reason"].lower() or "identifier" in job["reason"].lower()
    assert not ex.get("cached")
    assert not send(source)["ex"].get("cached")


@pytest.mark.parametrize("fmt", ["3,00,000.00", "300,000.00"])
def test_grouped_decimal(store, fmt):
    gross = "3,54,000.00" if fmt == "3,00,000.00" else "354,000.00"
    job = send(
        form(
            subtotal=fmt,
            total=gross,
            tax="54,000.00",
            item=f"LAT5440 | Latitude 5440 Notebook | 6 | 50,000.00 | {fmt}",
        )
    )
    assert job["status"] == "APPROVED", job["reason"]
    ex = job["ex"]
    assert ex["sources"]["total"]["raw"] == gross and gross in ex["pages"][0]["text"]
    assert ex["sources"]["items.0.net"]["raw"] == fmt
    assert ex["data"]["total"] == "354000.00"
    assert ex["data"]["items"][0]["price"] == "50000.00"
    assert Decimal(job["alloc"][0]["net"]) == Decimal("300000.00")
    assert ledger(store)["PO-101", "LAT5440"] == (0, 0)


@pytest.mark.parametrize(
    "bad",
    [
        "3,540,00.00",
        "354,00",
        "3.54.000,00",
        "354,000.00001",
        "354,,000",
        "3 54000.00",
        "-3,54,000.00",
        "3,54,000.00-",
        "(354,000.00)",
    ],
)
def test_unsafe_grouping(store, bad):
    before = ledger(store)
    job = send(form(total=bad))
    unchanged(store, before, job)
    assert job["ex"]["sources"]["total"]["raw"] == bad
    assert any("total" in message.lower() for message in job["ex"]["errors"])


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("-1,23,456.70", "-123456.70"),
        ("+1,234,567.8000", "1234567.8000"),
        ("1,234.05", "1234.05"),
        ("0.00", "0.00"),
    ],
)
def test_grouped_scale_and_sign(token, expected):
    value = amount(token, "INR")
    assert isinstance(value, Decimal)
    assert value.as_tuple() == Decimal(expected).as_tuple()


def test_layout_drift(store, monkeypatch):
    before = ledger(store)
    # Same upload name and company, independent document bytes.
    first = send(form(moved=True, total="3,54,000.00"))
    unchanged(store, before, first)
    ex = first["ex"]
    assert ex["route"] == "layout-review"
    assert (
        ex["data"]["items"][0]["net"] == "300000"
        and ex["data"]["items"][0]["price"] == "50000"
    )
    assert ex["sources"]["items.0.net"]["raw"] == "3,00,000"
    assert ex["sources"]["total"]["line"] == "Grand total: 3,54,000.00"
    assert ex["sources"]["number"]["box"] and ex["data"]["number"] == "AZ-428"
    assert "layout" in first["reason"].lower()
    missing = send(form(moved=True, number="AZ-429", total="3,62,000.00", date=""))
    unchanged(store, before, missing)
    assert not missing["ex"]["data"]["date"] and "date" not in missing["ex"]["sources"]
    assert (
        missing["ex"]["data"]["total"] == "362000.00"
        and "date" in missing["reason"].lower()
    )
    assert not missing["ex"].get("cached")
    assert any(c["label"] == "Tax and gross" and not c["ok"] for c in missing["checks"])
    data = form(number="CK-92")
    key = extract.cache_key("document")
    version = extract.TEMPLATE_VERSION
    monkeypatch.setattr(extract, "TEMPLATE_VERSION", "previous-layout")
    assert key != extract.cache_key("document")
    assert send(data)["status"] == "APPROVED"
    monkeypatch.setattr(extract, "TEMPLATE_VERSION", version)
    replay = send(data)
    assert replay["status"] == "REJECTED" and not replay["ex"].get("cached")


@pytest.mark.parametrize(
    ("extra", "code"),
    [
        ("Grand total: 999.00", "R04"),
        ("Bank details changed", "R28"),
    ],
)
def test_fallback_preserves_source_holds(store, monkeypatch, extra, code):
    before = ledger(store)
    proposal = extract.extract(form())["data"]

    def suggest(text, images, model_id, calls):
        calls.append({"model": model_id, "status": 200})
        return extract.Invoice.model_validate(proposal)

    monkeypatch.setattr(extract, "model", suggest)
    monkeypatch.setenv("PROOFLINE_READER", "nano")
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test")
    job = send(form(date="", extra=extra))
    unchanged(store, before, job)
    assert job["ex"]["calls"] and job["ex"]["data"]["date"]
    assert "date" not in job["ex"]["sources"]
    assert job["ex"]["sources"]["total"]["raw"] == "354000.00"
    assert any(h["rule"] == code for h in job["ex"]["holds"])
    assert (
        app.review(job["id"], "approve", {"note": "Checked extracted fields"})
        == "REVIEW"
    )
    unchanged(store, before, app.detail(job["id"]))


def test_orientation_timeout(store, monkeypatch):
    before = ledger(store)

    def timeout(*args):
        raise subprocess.TimeoutExpired("tesseract", 1)

    monkeypatch.setattr(page_reader, "ocr_rows", timeout)
    held = send(scan(90))
    unchanged(store, before, held)
    assert "timed out" in held["reason"] and held["ex"]["pages"][0]["attempts"] == 0


def test_page_local_sources(store):
    with fitz.open() as doc:
        p = doc.new_page()
        p.insert_text(
            (40, 100), "Delivery receipt supplied with invoice for inspector review"
        )
        cover = doc.tobytes()
    job = send(join(cover, scan(270)))
    ex = job["ex"]
    assert job["status"] == "REVIEW" and not job["alloc"]
    assert [page["rotation"] for page in ex["pages"]] == [0, 270]
    assert ex["sources"]["total"]["page"] == ex["evidence"]["total"][0] == 2
    assert app.preview(job["id"], 1, "total").body == app.preview(job["id"], 1).body
    assert app.preview(job["id"], 2, "total").body != app.preview(job["id"], 2).body


@pytest.mark.parametrize(
    ("raw", "currency"),
    [
        ("12,34,567.80", "USD"),
        ("1,234.00", ""),
        ("1,234.25", "EUR"),
        ("1.234,56", "INR"),
    ],
)
def test_currency_specific_separators(raw, currency):
    with pytest.raises(ValueError):
        amount(raw, currency)


def test_ambiguous_columns(store):
    before = ledger(store)
    with fitz.open(stream=form(), filetype="pdf") as doc:
        p = doc[0]
        # A renamed price column is not proof that it is still a unit price.
        p.add_redact_annot(p.search_for("UNIT PRICE")[0])
        p.apply_redactions()
        job = send(doc.tobytes())
    unchanged(store, before, job)
    assert job["ex"]["route"] == "layout-review" and not job["ex"]["data"]["items"]
    assert "column" in job["reason"].lower()


def test_new_amount_label(store):
    before = ledger(store)
    job = send(form(extra="Remaining balance due: 5,12,000.00"))
    unchanged(store, before, job)
    assert "Unknown amount" in job["reason"] and job["ex"]["route"] == "layout-review"


def test_ocr_confidence_is_not_authority(store, monkeypatch):
    # A realistic TSV line with high word confidence but unresolved blur.
    # Isolate the gate: even a digit-for-digit match must not silently post.
    from copy import deepcopy

    pages, _ = extract.read_pdf(form())
    page = pages[0]
    page["method"] = "OCR"
    page["route"] = "tesseract-tsv"
    for row in page["_rows"]:
        if row["line"].startswith("Total:"):
            row["words"] = [(7, len(row["line"]), row["box"], 99.9, True)]
    monkeypatch.setattr(extract, "read_pdf", lambda body: (deepcopy(pages), []))
    before = ledger(store)
    job = send(form())
    unchanged(store, before, job)
    assert job["ex"]["data"]["total"] == "354000.00"
    assert "blurred digits" in job["reason"] and "total amount" in job["reason"]


def test_bad_line_is_not_reconstructed(store):
    before = ledger(store)
    job = send(form(item="LAT5440 | Latitude 5440 Notebook | 6 | 5,00,00 | 300000.00"))
    unchanged(store, before, job)
    assert job["ex"]["sources"]["items.0.price"]["raw"] == "5,00,00"
    assert not job["ex"]["data"]["items"][0]["price"]
    assert "items.0.price" in job["reason"]
