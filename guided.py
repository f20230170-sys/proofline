"""Synthetic teaching documents. Independent of all scored corpora."""

from functools import lru_cache

import pymupdf

from generate import pdf, root, split_invoice

CASES = {}


def add(group, slug, title, hint, **options):
    name = f"{17 + len(CASES):02}-{slug}.pdf"
    CASES[name] = (dict(file=name, group=group, title=title, hint=hint), options)


def catalogue():
    return [meta for meta, _ in CASES.values()]


for slug, title, options in [
    ("alternate-date", "Unfamiliar date", dict(day="", extra="Bill date: 2026-12-17")),
    ("missing-number", "Missing reference", dict(no="")),
    (
        "missing-supplier",
        "Missing supplier code",
        dict(v="", vendor_name="Horizon Supply"),
    ),
    ("missing-day", "No date evidence", dict(day="", variant=True)),
    (
        "scan-date",
        "Image with a date note",
        dict(scan=True, day="", extra="Bill date: 2026-12-16"),
    ),
    (
        "ambiguous-date",
        "Two date claims",
        dict(day="", extra="Bill date: 2026-12-17\nBill date: 2026-12-18"),
    ),
]:
    add(
        "Reader",
        slug,
        title,
        {
            "alternate-date": "Compare the Bill date note with the proposed date. A proposal alone cannot release payment.",
            "missing-number": "Look for a blank invoice number. A PO number cannot replace it.",
            "missing-supplier": "Can the registered name resolve the missing supplier code without a model call?",
            "missing-day": "Verify that an absent date stays unresolved even if the model suggests one.",
            "scan-date": "Trace the image through OCR before inspecting the date suggestion.",
            "ambiguous-date": "Compare the two competing dates. Which evidence requires a reviewer?",
        }[slug],
        **options,
    )

for slug, title, sku, desc in [
    ("exact-box", "Unique item", "BOX", "Shipping box"),
    ("box-name", "Description only", "?", "Shipping box"),
    ("box-paraphrase", "Similar wording", "?", "Corrugated dispatch carton"),
    ("wrong-sku", "Conflicting SKU", "PEN", "Shipping box"),
    ("competing", "Competing laptops", "?", "Latitude Notebook"),
    ("model-number", "Specific laptop", "?", "Latitude 5430 Notebook"),
]:
    laptop = slug in ("competing", "model-number")
    price = 50000 if laptop else 100
    add(
        "Order search",
        slug,
        title,
        {
            "exact-box": "Find the order by SKU. Compare the deterministic match with any model advice.",
            "box-name": "Check whether the printed description uniquely identifies a line without its SKU.",
            "box-paraphrase": "Compare carton with shipping box. Semantic proximity alone cannot authorise a match.",
            "wrong-sku": "Does a similar description override an incompatible product code?",
            "competing": "Compare the two Dell models. The invoice omits the model number.",
            "model-number": "Contrast this with 27. The 5430 reference distinguishes the correct order.",
        }[slug],
        po="",
        v="V001" if laptop else "V006",
        items=[f"{sku} | {desc} | 1 | {price} | {price}"],
        net=price,
    )

for slug, title, hint, opts in [
    (
        "boundary",
        "At tolerance",
        "Compare ₹102 with a ₹100 order and inspect the remaining net.",
        dict(price=102),
    ),
    (
        "over-price",
        "Beyond tolerance",
        "Look for the price policy citation and version.",
        dict(price=103),
    ),
    (
        "excess",
        "Quantity overrun",
        "Compare 101 boxes with the outstanding balance.",
        dict(qty=101),
    ),
    (
        "tax",
        "Alternate tax rate",
        "Check the 28% calculation. Arithmetic alone cannot verify legal tax rates.",
        dict(rate=28),
    ),
    (
        "gross",
        "Incorrect gross",
        "Reconcile subtotal and tax against the stated total.",
        dict(total=125),
    ),
    (
        "unknown",
        "Unknown order",
        "Check the reference before trusting similar items.",
        dict(po="PO-999"),
    ),
    (
        "other-owner",
        "Different supplier",
        "The order belongs to a different supplier.",
        dict(po="PO-202"),
    ),
    (
        "suspended",
        "Suspended vendor",
        "Check register status even when the line matches.",
        dict(v="V005", po="PO-505", items=["PEN | Ink pen | 1 | 100 | 100"]),
    ),
    (
        "identity",
        "Vendor conflict",
        "Compare the printed name with the registered supplier.",
        dict(vendor_name="Olive Works"),
    ),
    (
        "revision",
        "Orphan correction",
        "Trace the claimed replacement to its original.",
        dict(revision="HS-UNKNOWN"),
    ),
    (
        "rotated",
        "Sideways scan",
        "Inspect OCR orientation and source confidence.",
        dict(scan=True, rotate=True),
    ),
    (
        "split",
        "Two orders",
        "Use a fresh register before 01. Check both allocations together.",
        dict(split=True),
    ),
    (
        "rollback",
        "Blocked split",
        "Use a fresh register. An excessive second line must block both.",
        dict(split=True, qty=11),
    ),
    (
        "repeat",
        "Repeat upload",
        "Run twice. Compare cached extraction with the new duplicate check.",
        dict(qty=2),
    ),
]:
    add("Policy" if len(CASES) < 18 else "Safeguards", slug, title, hint, **opts)


for slug, title, hint in [
    (
        "blur",
        "Out of focus",
        "The date is blurred. Compare the OCR text with the proposed date.",
    ),
    (
        "faded",
        "Faded photocopy",
        "Inspect the washed-out invoice reference before accepting a suggestion.",
    ),
    (
        "compressed",
        "Low resolution",
        "Check the damaged total against the printed subtotal and tax.",
    ),
    ("skew", "Crooked scan", "Compare the tilted date field with the OCR output."),
    (
        "blur-implied",
        "Blurry scan · implied PO",
        "The invoice number is obscured and no PO is printed. Inspect the source hold and policy evidence before opening 48.",
    ),
]:
    add("Damaged scans", slug, title, hint, scanned_copy=True)


add(
    "Damaged scans",
    "clear-rescan",
    "Clear rescan · implied PO",
    "Same Dell invoice as 47. Inspect the shortlist and model advice. The original review stays open until resolved.",
    no="SCAN-47",
    v="V001",
    po="",
    day="2026-12-17",
    items=["? | Latitude 5430 Notebook | 1 | 50000 | 50000"],
    net=50000,
    scan=True,
)


add(
    "Routine orders",
    "soft-focus",
    "Soft-focus copy",
    "Compare the readable amounts with the damaged scans. Run 92 after 49.",
    scanned_copy=True,
)

# Repeated deliveries share orders, never invoice numbers. Fit the seeded balances.
for n in range(50, 92):
    day = f"2026-12-{1 + (n - 50) % 26:02}"
    if n < 56:
        vendor, po, sku, item, price = (
            "V001",
            "PO-102",
            "LAT5430",
            "Latitude 5430 Notebook",
            50000,
        )
    elif n < 62:
        vendor, po, sku, item, price = "V007", "PO-707", "LAMP", "Task lamp", 1000
    elif n < 66:
        vendor, po, sku, item, price = "V004", "PO-404", "INK", "Print cartridge", 2500
    elif n < 68:
        vendor, po, sku, item, price = "V002", "PO-202", "DESK", "Standing desk", 10000
    else:
        vendor, po, sku, item, price = "V006", "PO-606", "BOX", "Shipping box", 100
    qty = 1
    unit = price if n < 68 else [100, 99, 101, 98, 102][n % 5]
    inclusive = n % 7 == 0
    lines = [f"{sku} | {item} | {qty} | {unit} | {unit * qty}"]
    group = (
        "Routine orders"
        if n < 62
        else "Partial deliveries"
        if n < 76
        else "Amounts and terms"
    )
    add(
        group,
        f"{sku.lower()}-delivery",
        f"{item} · {po}",
        f"{day} · {qty} unit at ₹{unit:,}. "
        + (
            "Reconcile inclusive tax."
            if inclusive
            else "Check the remaining balance and payment terms."
        ),
        v=vendor,
        po=po,
        items=lines,
        net=unit * qty,
        inc=inclusive,
        day=day,
        variant=n % 3 == 0,
        terms=["2/10 Net 30", "Net 30", "1.5%/10, Net 30"][n % 3],
    )

for n, original in enumerate([49, 50, 56, 62, 68, 70, 74, 81, 90], 92):
    source = list(CASES)[original - 17]
    if n in {92, 93, 96, 99}:
        add(
            "Duplicate controls",
            "exact-copy",
            f"Identical file · {original}",
            f"Approve {original} first. A renamed copy has the same file hash.",
            copy_of=source,
        )
    else:
        kwargs = CASES[source][1].copy()
        kwargs.update(no=f"DEMO-{original}", variant=not kwargs["variant"])
        if n == 100:
            kwargs["po"] = "PO-202"
        add(
            "Duplicate controls",
            "changed-reference" if n == 100 else "reissued",
            f"Resubmission · {original}",
            f"Approve {original} first. Check the same supplier, invoice ID, date and total despite a changed "
            + ("PO." if n == 100 else "layout."),
            **kwargs,
        )


@lru_cache(maxsize=len(CASES))
def render(name):
    opts = CASES[name][1].copy()
    if "copy_of" in opts:
        return render(opts["copy_of"])
    if opts.get("scanned_copy"):
        return (root / "scans" / name).read_bytes()
    no = "DEMO-" + name.partition("-")[0]
    if opts.pop("split", False):
        return split_invoice(no=no, **opts)
    qty = opts.pop("qty", 1)
    price = opts.pop("price", 100)
    rotated = opts.pop("rotate", False)
    options = dict(
        v="V006",
        po="PO-606",
        no=no,
        items=[f"BOX | Shipping box | {qty} | {price} | {qty * price}"],
        net=qty * price,
    )
    raw = pdf(**(options | opts))
    if opts.get("scan"):
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            if rotated:
                doc[0].set_rotation(90)
            doc.xref_set_key(-1, "ID", "null")
            return doc.tobytes(no_new_id=True)
    return raw
