"""Harbor: synthetic invoices without PO or SKU references. No Dock inputs."""

import csv
from pathlib import Path

from evaluation.corpus import render

ROOT = Path(__file__).parent


def cases():
    with (ROOT / "cases.csv").open() as src:
        return list(csv.DictReader(src))


def inputs():
    from generate import header

    docs, orders = [], [header]
    vendors = {}
    for i, row in enumerate(cases(), 1):
        vendor = row["vendor"]
        code = vendors.setdefault(vendor, f"V{501 + len(vendors)}")
        po = f"PO-{4100 + i}"
        orders.append(
            [
                code,
                vendor,
                "Approved",
                po,
                "Open",
                "INR",
                f"ART{i:03}",
                row["product"],
                "10",
                "1000",
                "0",
                "0",
            ]
        )
        docs.append(
            render(f"""Supplier invoice
Invoice No: HB-{i:03}
Vendor: {vendor}
Vendor ID: {code}
Invoice Date: 2026-11-10
Currency: INR
SKU / Description / Qty / Unit price / Net
Item: ? | {row["billed"]} | 1 | 1000 | 1000
Subtotal: 1000
Tax rate: 18%
Tax: 180
Total: 1180""")
        )
    return docs, orders
