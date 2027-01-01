"""Quay v1: input bytes and independently authored labels. Never import the demo generator."""

import csv
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).parent
HEADER = ("vendor", "number", "date", "currency", "total")
LINE = ("sku", "qty", "price", "net", "po")


def digest(value):
    return sha256(value).hexdigest()


def render(page):
    """Stable metadata, no clock, case ID, expected decision or derived financial data."""
    stream = BytesIO()
    pdf = Canvas(stream, pagesize=(595, 842), invariant=1, pageCompression=0)
    pdf.setTitle("Synthetic invoice - not payable")
    for i, line in enumerate(page.splitlines()):
        pdf.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 12)
        pdf.drawString(35, 786 - i * 26, line)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(35, 40, "SYNTHETIC DOCUMENT - NOT PAYABLE")
    pdf.save()
    return stream.getvalue()


def corpus():
    # Each arm gets the same PDF bytes, sequence and approved supplier register.
    pages = (ROOT / "pages.txt").read_text().strip().split("\n---\n")
    pdfs = [render(page) for page in pages]
    rows = list(csv.reader((ROOT / "orders.csv").read_text().splitlines()))
    gold = list(csv.DictReader((ROOT / "gold.csv").read_text().splitlines()))
    policy = json.loads((ROOT / "policy.json").read_text())
    if not (len(gold) == len(set(pdfs)) == len(pdfs) == 14) or [
        row["case"] for row in gold
    ] != [f"H{i:02}" for i in range(1, 15)]:
        raise ValueError("Incomplete, duplicated or reordered holdout")
    # Pin canonical inputs, not volatile PDF producer metadata. Same-process replay
    # additionally checks actual document hashes against persisted job digests.
    manifest = {
        "policy": policy,
        "gold": gold,
        "pages": pages,
        "orders": rows,
        "renderer": digest(Path(__file__).read_bytes()),
        "controls": {
            name: digest((ROOT.parent / name).read_bytes())
            for name in (
                "rules.py",
                "system_one.py",
                "decide_worker.py",
                "disclosure.py",
                "routing.py",
                "extract.py",
                "page_reader.py",
                "local_readers.py",
                "mobile_ocr.py",
                "intelligence.py",
                "semantic.py",
                "bge_worker.py",
                "policy.py",
                "migrations/versions/006_retrieval.py",
                "app.py",
                "invoice_pipeline.py",
                "invoice_posting.py",
                "invoice_views.py",
                "register_input.py",
                "deployment.py",
                "workflow.py",
                "automation_local.py",
                "migrations/versions/007_workflow.py",
                "supplier.py",
                "evidence.py",
                "reconciliation.py",
                "po_lines.py",
                "order_lookup.py",
                "migrations/po_projection_v1.py",
            )
        },
        "route": "local-no-providers",
        "ledger": "sqlite-default-2pct",
    }
    key = digest(json.dumps(manifest, sort_keys=True).encode())
    return key, policy, gold, pdfs, rows
