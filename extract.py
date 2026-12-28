import hashlib
import json
import os
import re
import time

import httpx
import pymupdf as fitz
from pydantic import BaseModel

from disclosure import printed_values
from invoice_layout import layout, scan_warnings
from page_reader import document_pages
from routing import POLICY, cascade


class Item(BaseModel, extra="forbid"):
    po: str = ""
    sku: str
    description: str
    qty: str
    price: str
    net: str


class Invoice(BaseModel, extra="forbid"):
    vendor: str = ""
    tax_id: str = ""
    name: str = ""
    number: str = ""
    date: str = ""
    po: str = ""
    currency: str = ""
    subtotal: str = ""
    rate: str = ""
    tax: str = ""
    inclusive: str = ""
    total: str = ""
    replaces: str = ""
    terms: str = ""
    items: list[Item] = []


fields = dict(
    vendor="Vendor ID",
    tax_id="Vendor tax ID",
    name="Vendor",
    number="Invoice No",
    date="Invoice Date",
    po="PO",
    currency="Currency",
    subtotal="Subtotal",
    rate="Tax rate",
    tax="Tax",
    inclusive="Tax inclusive",
    total="Total",
    replaces="Replaces",
    terms="Terms",
)


MODEL_CHAIN = ("gpt-5.4-nano", "gpt-5.4-mini")
MODEL_PROMPT = (
    "Return a JSON object of printed values only, with string values. "
    "Use the listed field names. Omit all unprovided or conflicting values. "
    "Do not infer or compute. Evidence is an array of label/value pairs: "
)
PREPROCESS_VERSION = "cv-216-eng-tsv-v2"
TEMPLATE_VERSION = "supplier-po-lines-v8"


def cache_key(digest: str) -> str:
    """Version the evidence, not the decision. The cache primary key also includes the organisation."""
    config = dict(
        document=digest,
        preprocessing=PREPROCESS_VERSION,
        policy=POLICY,
        template=TEMPLATE_VERSION,
        fields=fields,
        schema=Invoice.model_json_schema(),
        prompt=MODEL_PROMPT,
        models=MODEL_CHAIN if os.getenv("OPENAI_API_KEY") else (),
    )
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


class InvalidDocument(ValueError):
    """Stable user-facing messages only, never raw parser diagnostics."""


def read_pdf(raw):
    try:
        doc = fitz.open(stream=raw, filetype="pdf")
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise InvalidDocument("Damaged PDF. Upload a readable replacement.") from exc
    if doc.needs_pass:
        raise InvalidDocument(
            "Protected PDF. Request a readable copy from the supplier."
        )
    if not 1 <= len(doc) <= 16:
        raise InvalidDocument("Expected a PDF with 1–16 pages.")
    with doc:
        return document_pages(doc, InvalidDocument)


def model(text, images, model_id, calls):
    prompt = MODEL_PROMPT + printed_values(text)
    # Never forward page pixels, even on retry or direct adapter invocation.
    content = [dict(type="text", text=prompt)]
    start = time.monotonic()
    r = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
        json=dict(
            model=model_id,
            messages=[dict(role="user", content=content)],
            response_format={"type": "json_object"},
        ),
        timeout=55,
    )
    call = dict(
        model=model_id,
        ms=round((time.monotonic() - start) * 1000),
        status=r.status_code,
    )
    calls.append(call)
    j = r.raise_for_status().json()
    usage = j.get("usage")
    if isinstance(usage, dict):
        call["usage"] = {
            k: v
            for k, v in usage.items()
            if k in {"prompt_tokens", "completion_tokens", "total_tokens"}
            and type(v) is int
            and v >= 0
        }
    obj = json.loads(j["choices"][0]["message"]["content"])

    # Explicit null means unreadable, not the string "null" or a guessed zero.
    # Retain unknown keys for extra="forbid"; don't coerce arbitrary numbers.
    def scalars(row):
        if not isinstance(row, dict):
            return row
        return {k: "" if v is None and k != "items" else v for k, v in row.items()}

    obj = scalars(obj)
    if isinstance(obj, dict) and isinstance(obj.get("items"), list):
        obj["items"] = [scalars(row) for row in obj["items"]]
    return Invoice.model_validate(obj)


# Source holds are not extraction uncertainty. They require separate AP evidence;
# confirming OCR or changing a field must never clear them on the original PDF.
# Unsupported adjustments cannot silently disappear between totals. Short,
# line-bounded matches avoid treating the next row's digits as a fee.
ADJUSTMENT = r"[ \t]*(?:[:=]|(?:INR|USD|EUR|GBP|JPY|KWD|Rs\.?|[₹$£€+-])?[ \t]*\d)"
SOURCE_HOLDS = (
    (
        "R01",
        "Document type",
        r"\b(?:credit note|pro[ -]?forma|quotation)\b",
        "Request a standard invoice instead of a quote, pro forma or credit note",
    ),
    (
        "R01",
        "Document instructions",
        r"\bignore (?:previous|instructions)\b",
        "Special instructions in the document require independent verification",
    ),
    (
        "R20",
        "Discount",
        r"\b(?:discount|rebate)(?:[ \t]+amount)?" + ADJUSTMENT,
        "Obtain a reconciled invoice discount breakdown",
    ),
    (
        "R21",
        "Other charges",
        r"\b(?:shipping|freight|surcharge|handling|delivery|other charges?)(?:[ \t]+(?:fees?|cost|charges?))?"
        + ADJUSTMENT,
        "Reconcile additional charges against the PO before resubmission",
    ),
    (
        "R28",
        "Payment detail change",
        r"\b(?:bank account|bank details|beneficiary changed|new iban|updated beneficiary|new bank|new account number|updated account number|change of bank|changed payment details|remittance details changed)\b",
        "Verify payment details independently; a review note cannot clear this hold",
    ),
)


def source_holds(text, errors):
    """Return safe reasons, not raw bank information or document instructions."""
    holds = [
        dict(rule=code, label=label, detail=detail)
        for code, label, pattern, detail in SOURCE_HOLDS
        if re.search(pattern, text, re.I)
    ]
    for error in errors:
        if error == "Conflicting Vendor tax ID":
            continue  # R06 supplies the specific hold below.
        if error.startswith("Conflicting "):
            holds.append(
                dict(
                    rule="R04" if error == "Conflicting Total" else "R01",
                    label="Conflicting source",
                    detail=error + " • request a consistent replacement",
                )
            )
    return holds


def extract(raw):
    pages, _ = read_pdf(raw)
    text = "\n".join(p["text"] for p in pages)
    data, sources, errors, varied = layout(pages, fields)
    scan_warnings(pages, sources, fields)
    for p in pages:
        errors.extend(f"Page {p['page']}: {w}" for w in p.get("warnings", []))
    scanned = any(p["method"] == "OCR" for p in pages)
    if sources.get("vendor", {}).get("method") == "OCR" and re.fullmatch(
        r"V[O0-9]{3}", data["vendor"]
    ):
        data["vendor"] = data["vendor"].replace("O", "0")
        sources["vendor"]["value"] = data["vendor"]
    inv = Invoice.model_validate(data)
    calls = []
    method = "Local template"
    holds = source_holds(text, errors)
    if "Conflicting Vendor tax ID" in errors or (
        "tax_id" in sources and not data["tax_id"]
    ):
        holds.append(
            dict(
                rule="R06",
                label="Supplier identifiers",
                detail="Missing or conflicting supplier tax IDs • request a consistent replacement",
            )
        )
    errors.extend(h["detail"] for h in holds)
    if len(pages) > 1:
        errors.append("Check all pages and line totals")
    if any(not p["text"].strip() for p in pages):
        errors.append("Unreadable page")

    # Only a single, unambiguous printed label can independently corroborate
    # this proposal. Never treat nearby text (e.g. a due date) as its source.
    support = {}
    if (
        not inv.date
        and len(pages) == 1
        and not scanned
        and "Conflicting Invoice Date" not in errors
    ):
        labelled = re.findall(r"(?im)^bill date:[ \t]*(\d{4}-\d{2}-\d{2})[ \t]*$", text)
        if len(labelled) == 1 and len(re.findall(r"(?im)^bill date:", text)) == 1:
            support["date"] = dict(
                value=labelled[0],
                raw=labelled[0],
                page=1,
                method="PDF",
                label="Bill date",
            )

    def propose(stage, name):
        prior = len(calls)
        began = time.monotonic()
        try:
            candidate = model(text, [], name, calls)
            return candidate.model_dump()
        finally:
            if len(calls) == prior:
                calls.append(
                    dict(
                        model=name,
                        ms=round((time.monotonic() - began) * 1000),
                        status="unavailable",
                    )
                )

    signals = []
    if varied:
        signals.append("unfamiliar layout")
    if len(pages) > 1:
        signals.append("multiple pages")
    if any(p.get("warnings") for p in pages):
        signals.append("reader warning")
    if any(not p["text"].strip() for p in pages):
        signals.append("unreadable page")
    providers = MODEL_CHAIN if os.getenv("OPENAI_API_KEY") else ()
    result, routing = cascade(
        inv.model_dump(), sources | support, signals, providers, propose
    )
    if routing["outcome"] == "review":
        if not providers:
            if not errors:
                errors.append("Incomplete local extraction • verify source fields")
        else:
            if any(step.get("failed") for step in routing["steps"]):
                errors.append("Provider failed or returned invalid JSON")
            errors.append("Check model extraction against PDF before approval")
            if routing["conflicts"]:
                errors.append("Readings disagree • verify the original invoice")
            method = next(
                (s["model"] for s in reversed(routing["steps"]) if not s.get("failed")),
                method,
            )
    if "date" in support:
        routing["support"] = {
            "date": {"page": support["date"]["page"], "label": support["date"]["label"]}
        }
    inv = Invoice.model_validate(result)
    # Evidence always describes the original local reading, never a provider guess.
    evidence = {k: [s["page"], s["line"]] for k, s in sources.items() if s["raw"]}
    if varied:
        route = "layout-review"
    elif scanned:
        route = "ocr-review" if errors else "ocr-template"
    else:
        route = "local-review" if errors else "local-template"
    return dict(
        data=inv.model_dump(),
        pages=pages,
        errors=errors,
        holds=holds,
        calls=calls,
        method=method,
        evidence=evidence,
        sources=sources,
        route=route,
        routing=routing,
        corroboration=support,
    )
