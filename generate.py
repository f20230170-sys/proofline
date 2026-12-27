"""Regenerate the fictional PO register and independent PDF fixtures."""

import csv
import io
from pathlib import Path

import pymupdf as fitz
from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas

root = Path(__file__).parent / "samples"
root.mkdir(exist_ok=True)
header = "vendor_id,vendor,status,po,po_status,currency,sku,description,quantity,price,prior_qty,prior_net".split(
    ","
)
rows = [
    [
        "V001",
        "Dell Technologies",
        "Approved",
        "PO-101",
        "Open",
        "INR",
        "LAT5440",
        "Latitude 5440 Notebook",
        10,
        50000,
        4,
        200000,
    ],
    [
        "V001",
        "Dell Technologies",
        "Approved",
        "PO-102",
        "Open",
        "INR",
        "LAT5430",
        "Latitude 5430 Notebook",
        10,
        50000,
        0,
        0,
    ],
    [
        "V002",
        "Atlas Office",
        "Approved",
        "PO-202",
        "Open",
        "INR",
        "DESK",
        "Standing desk",
        10,
        10000,
        0,
        0,
    ],
    [
        "V003",
        "Northstar Systems",
        "Approved",
        "PO-303",
        "Open",
        "INR",
        "LAP",
        "Business laptop",
        1,
        50000,
        0,
        0,
    ],
    [
        "V003",
        "Northstar Systems",
        "Approved",
        "PO-303",
        "Open",
        "INR",
        "MON",
        "Monitor",
        1,
        10000,
        0,
        0,
    ],
    [
        "V003",
        "Northstar Systems",
        "Approved",
        "PO-303",
        "Open",
        "INR",
        "KEY",
        "Keyboard",
        1,
        2000,
        0,
        0,
    ],
    [
        "V004",
        "Juniper Print",
        "Approved",
        "PO-404",
        "Open",
        "INR",
        "INK",
        "Print cartridge",
        20,
        2500,
        0,
        0,
    ],
    [
        "V005",
        "Paper Kite",
        "Suspended",
        "PO-505",
        "Open",
        "INR",
        "PEN",
        "Ink pen",
        10,
        100,
        0,
        0,
    ],
    [
        "V006",
        "Horizon Supply",
        "Approved",
        "PO-606",
        "Open",
        "INR",
        "BOX",
        "Shipping box",
        100,
        100,
        0,
        0,
    ],
    [
        "V007",
        "Olive Works",
        "Approved",
        "PO-707",
        "Open",
        "INR",
        "LAMP",
        "Task lamp",
        10,
        1000,
        0,
        0,
    ],
]


def pdf(
    v="V001",
    no="INV-505",
    po="PO-101",
    items=("LAT5440 | Latitude 5440 Notebook | 6 | 50000 | 300000",),
    net=300000,
    rate=18,
    inc=False,
    scan=False,
    revision="",
    variant=False,
    day="2026-12-12",
    extra="",
    total=None,
    vendor_name=None,
    line_orders=False,
    terms="2/10 Net 30",
):
    vendor = next((r[1] for r in rows if r[0] == v), v)
    if vendor_name is not None:
        vendor = vendor_name
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(595, 842), invariant=1)
    color = "#203f58" if variant else "#145943"

    def line(x, y, t, size=12, b=False, col="#182d34"):
        c.setFont("Helvetica-Bold" if b else "Helvetica", size)
        c.setFillColor(col)
        c.drawString(x, 842 - y, t)

    c.setFillColor(color)
    c.rect(0, 710, 595, 132, fill=1, stroke=0)
    line(38, 51, "SUPPLIER  /  ACCOUNTS", 10, True, "#d3eae2")
    line(38, 97, vendor, 24, True, "#ffffff")
    line(427, 97, "INVOICE", 21, True, "#ffffff")
    meta = [
        f"Vendor ID: {v}",
        f"Vendor: {vendor}",
        f"Invoice No: {no}",
        f"Invoice Date: {day}",
        f"PO: {po}",
        "Currency: INR",
    ]
    if variant:
        meta = meta[::-1]
    for i, m in enumerate(meta):
        line(38, 174 + 23 * i, m)
    line(
        38,
        343,
        ("PO / " if line_orders else "")
        + "SKU   /   DESCRIPTION   /   QUANTITY   /   UNIT PRICE   /   NET",
        11,
        True,
        color,
    )
    for i, t in enumerate(items):
        line(38, 378 + 24 * i, "Item: " + t, 11)
    if revision:
        line(38, 476, "Replaces: " + revision)
    if extra:
        for n, note in enumerate(extra.splitlines()):
            line(38, 494 + n * 14, note, 10)
    tax = round(net * rate / 100, 2)
    vals = (
        [f"Tax inclusive: {rate}%"]
        if inc
        else [f"Subtotal: {net:.2f}", f"Tax rate: {rate}%", f"Tax: {tax:.2f}"]
    ) + [f"Total: {total if total is not None else net + tax:.2f}"]
    for i, val in enumerate(vals):
        line(310, 540 + 33 * i, val, 15, True, color)
    if terms:
        line(38, 742, f"Terms: {terms}")
    line(
        38,
        797,
        "SYNTHETIC DOCUMENT     /     PROOFLINE DEMO     /     NOT PAYABLE",
        9,
        True,
        color,
    )
    c.save()
    raw = buf.getvalue()
    if scan:
        d = fitz.open(stream=raw, filetype="pdf")
        pix = d[0].get_pixmap(matrix=fitz.Matrix(2, 2))
        a = fitz.open()
        p = a.new_page(width=595, height=842)
        p.insert_image(p.rect, stream=pix.tobytes())
        raw = a.tobytes(deflate=True)
    return raw


cases = {
    "01-clean": {},
    "02-ambiguous": dict(
        no="INV-506",
        po="",
        items=["? | Latitude Notebook | 1 | 50000 | 50000"],
        net=50000,
    ),
    "03-implied": dict(
        no="INV-507",
        po="",
        items=["? | Latitude 5430 Notebook | 1 | 50000 | 50000"],
        net=50000,
    ),
    "04-bundle": dict(
        v="V003",
        no="NS-31",
        po="PO-303",
        items=["LAP+MON+KEY | Workstation kit | 1 | 62000 | 62000"],
        inc=True,
        net=62000,
    ),
    "05-opaque-bundle": dict(
        v="V003",
        no="NS-32",
        po="PO-303",
        items=["? | Workstation kit | 1 | 62000 | 62000"],
        inc=True,
        net=62000,
    ),
    "06-regenerated": dict(variant=True),
    "07-discrepancy": dict(
        v="V007",
        po="PO-707",
        no="OW-88",
        items=["LAMP | Task lamp | 5 | 1050 | 5250"],
        net=5250,
    ),
    "08-correction": dict(
        v="V007",
        po="PO-707",
        no="OW-88",
        items=["LAMP | Task lamp | 5 | 1000 | 5000"],
        net=5000,
        revision="OW-88",
    ),
    "09-scan": dict(
        v="V006",
        po="PO-606",
        no="HS-61",
        items=["BOX | Shipping box | 10 | 100 | 1000"],
        net=1000,
        scan=True,
    ),
    "10-missing-date": dict(day="", no="INV-508"),
    "11-overdraw": dict(
        no="INV-509",
        items=["LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000"],
        net=50000,
    ),
}
for i, n in enumerate([4, 4, 3]):
    cases[f"{12 + i}-partial"] = dict(
        v="V002",
        po="PO-202",
        no=f"AT-{i + 1}",
        items=[f"DESK | Standing desk | {n} | 10000 | {n * 10000}"],
        net=n * 10000,
    )
for i in [1, 2]:
    cases[f"{14 + i}-race"] = dict(
        v="V004",
        po="PO-404",
        no=f"JP-{i}",
        items=["INK | Print cartridge | 16 | 2500 | 40000"],
        net=40000,
    )


def split_invoice(
    *, header_po="PO-101, PO-102", second="PO-102", qty=1, reverse=False, **kwargs
):
    """Two independent order references. Leave the existing benchmark unchanged."""
    items = [
        "PO-101 | LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000",
        f"{second} | LAT5430 | Latitude 5430 Notebook | {qty} | 50000 | {qty * 50000}",
    ]
    return pdf(
        po=header_po,
        items=items[::-1] if reverse else items,
        net=(1 + qty) * 50000,
        line_orders=True,
        **kwargs,
    )


def procurement_demo():
    """Write only synthetic documents, outside the 16-case regression set."""
    target = root.parent / ".demo" / "procurement"
    target.mkdir(parents=True, exist_ok=True)
    with (target / "register.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([*header, "tax_id"])
        for row in rows:
            writer.writerow([*row, "SYN-IN-1010" if row[0] == "V001" else ""])
    for name, code in (("conflict", "SYN-IN-7777"), ("split", "SYN-IN-1010")):
        (target / (name + ".pdf")).write_bytes(
            split_invoice(
                no="DEMO-" + name.upper(),
                vendor_name="Dell Tech",
                extra="Vendor tax ID: " + code,
            )
        )
    return target


if __name__ == "__main__":
    with (root / "procurement.csv").open("w") as f:
        csv.writer(f).writerows([header] + rows)
    w = Workbook()
    for r in [header] + rows:
        w.active.append(r)
    w.save(root / "procurement.xlsx")
    for name, kw in cases.items():
        (root / (name + ".pdf")).write_bytes(pdf(**kw))
