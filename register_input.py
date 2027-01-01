"""Decode and validate purchase registers before applying ledger changes."""

import csv
import io
from decimal import localcontext
from typing import BinaryIO

from openpyxl import load_workbook

from generate import header
from rules import iso, num
from supplier import tax_token


def read_register(stream: BinaryIO, filename: str) -> tuple[list, list]:
    """Read the header and raw rows; keep formulas as supplied, not cached values."""
    data = stream.read(3_000_001)
    if len(data) > 3_000_000:
        raise ValueError("Register too large")
    if filename.lower().endswith(".xlsx"):
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        try:
            records = list(workbook.active.values)
        finally:
            workbook.close()
    else:
        records = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    if not records:
        raise ValueError("The purchase register is empty")
    return list(records[0]), records[1:]


def validated_register(records, columns=None):
    columns = header if columns is None else columns
    windows = ["valid_from", "valid_until"]
    if columns not in (
        header,
        [*header, "tax_id"],
        [*header, *windows],
        [*header, *windows, "tax_id"],
    ):
        raise ValueError(
            "Use the sample header, optional valid_from and valid_until then optional tax_id"
        )
    tax_owners = {}
    parsed = []
    seen = set()
    vendors = {}
    orders = {}
    for row in records:
        if len(row) != len(columns):
            raise ValueError("Incorrect column count")
        d = dict(zip(columns, [str(x).strip() if x is not None else "" for x in row]))
        if not all(d[col] for col in header):
            raise ValueError("Missing values")
        key = (d["po"], d["sku"])
        link = (d["vendor_id"], d["currency"], d["po_status"])
        if "valid_from" in d:
            if (
                not iso(d["valid_from"])
                or not iso(d["valid_until"])
                or d["valid_from"] >= d["valid_until"]
            ):
                raise ValueError("Invalid order dates")
            link += d["valid_from"], d["valid_until"]
        tax = d.get("tax_id", "")
        if tax:
            if not isinstance(row[-1], str) or not tax_token(tax):
                raise ValueError(
                    "Use a text tax ID with letters or digits and optional hyphens"
                )
            tax = d["tax_id"] = tax_token(tax)
            if tax_owners.setdefault(tax, d["vendor_id"]) != d["vendor_id"]:
                raise ValueError("One tax ID cannot identify different vendors")
        vendor = (d["vendor"], d["status"], tax)
        if (
            key in seen
            or orders.setdefault(d["po"], link) != link
            or vendors.setdefault(d["vendor_id"], vendor) != vendor
        ):
            raise ValueError("Conflicting vendor, order or SKU")
        seen.add(key)
        q, p, prev, net = [
            num(d[k]) for k in ["quantity", "price", "prior_qty", "prior_net"]
        ]
        # A product of two 12.4 source values can need 32 significant digits.
        with localcontext() as ctx:
            ctx.prec = 64
            ceiling = q * p
            if min(q, p) <= 0 or not 0 <= prev <= q or not 0 <= net <= ceiling:
                raise ValueError("Invalid quantity or value")
            d.update(qty_left=str(q - prev), net_left=str(ceiling - net))
        parsed.append(d)
    if not parsed:
        raise ValueError("No purchase orders")
    return parsed
