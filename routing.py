"""Evidence routing only. No balances, financial decisions or provider I/O here."""

from collections import defaultdict
from decimal import InvalidOperation

from invoice_layout import AMOUNTS, amount, uncertain

POLICY = "critical-source-single-v2"

# A single missing identity, amount or printed row prevents early exit. A score
# is a count of corroborated facts, never a probability supplied by a provider.
HEADER = {"number", "date", "name", "currency", "total"}
LINE = {"description", "qty", "price", "net"}
IDENTITY = {"vendor", "tax_id", "number", "currency", "po", "sku"}


def flatten(invoice):
    fields = {k: v for k, v in invoice.items() if k != "items"}
    for n, row in enumerate(invoice["items"]):
        fields.update({f"items.{n}.{k}": v for k, v in row.items()})
    return fields


def required(local, sources):
    paths = HEADER.copy()
    paths.update({"inclusive"} if local["inclusive"] else {"subtotal", "rate", "tax"})
    # Never let the candidate reduce the reference by omitting a line or field.
    for n in range(max(1, len(local["items"]))):
        paths.update(f"items.{n}.{key}" for key in LINE)
    paths.update(k for k, v in sources.items() if v.get("raw") and k != "terms")
    return paths


def canonical(key, value, currency):
    token = value.strip()
    if not token:
        return ""
    field = key.rsplit(".", 1)[-1]
    if field in AMOUNTS | {"rate", "inclusive"}:
        if field in {"rate", "inclusive"}:
            token = token.removesuffix("%").strip()
        try:
            return amount(token, currency)
        except (ValueError, InvalidOperation):
            # Malformed values are not comparable even to another malformed field.
            return None
    if field == "tax_id":
        return token.upper() if token.isascii() else None
    # No substring, fuzzy or number-only comparisons for identifiers.
    return token


def assessment(data, sources, needed, previous, warnings):
    values = flatten(data)
    conflicts = set()
    unsupported = set()
    # Count unexpected claims such as extra lines in the denominator too.
    paths = needed | {k for k, v in values.items() if v.strip() and k != "terms"}
    for key in paths:
        raw = values.get(key, "")
        ref = sources.get(key)
        val = canonical(key, raw, data["currency"])
        printed = ref and canonical(key, ref["value"], data["currency"])
        if (
            not raw.strip()
            or val is None
            or not ref
            or printed != val
            or uncertain(key, ref)
        ):
            unsupported.add(key)
        if raw.strip() and val is not None:
            if previous[key] - {val}:
                conflicts.add(key)
            previous[key].add(val)
    return dict(
        required=len(paths),
        supported=len(paths - unsupported),
        unconfirmed=sorted(unsupported),
        conflicts=sorted(conflicts),
        signals=warnings,
    )


def reason(step):
    if step["conflicts"]:
        return "Different readings of " + ", ".join(step["conflicts"][:5])
    if step["unconfirmed"]:
        return "Check source for " + ", ".join(step["unconfirmed"][:5])
    if step["signals"]:
        return "Check document: " + ", ".join(step["signals"])
    return "All required fields supported by their source"


def cascade(local, sources, signals, provider_ids, propose):
    """At most one generative proposal per attempt; never choose the latest answer by default."""
    needed = required(local, sources)
    seen = defaultdict(set)
    first = assessment(local, sources, needed, seen, signals)
    uncertain_read = bool(first["unconfirmed"] or signals)
    steps = [
        dict(
            model="local",
            outcome="escalate" if uncertain_read else "complete",
            reason=reason(first),
            **first,
        )
    ]
    route = dict(policy=POLICY, steps=steps, outcome="local", conflicts=[])
    if not uncertain_read:
        return local, route
    route["outcome"] = "review"
    if not first["unconfirmed"]:
        # A complete reading with only document warnings needs a person, not another extraction.
        steps[0]["outcome"] = "review" if provider_ids else "offline"
        return local, route
    if not provider_ids:
        steps[0]["outcome"] = "offline"
        return local, route

    name = provider_ids[0]
    try:
        candidate = propose(0, name)
    except Exception:
        # Never serialise an HTTP body, provider exception or prompt.
        steps.append(
            dict(
                model=name,
                outcome="review",
                reason="Provider failed or returned invalid JSON",
                failed=True,
            )
        )
        return local, route
    date = candidate["date"].strip()
    # A printed alternate date label is independent evidence, not a second model vote.
    if "date" in sources and not local["date"]:
        printed = canonical("date", sources["date"]["value"], local["currency"])
        if printed is not None:
            seen["date"].add(printed)
    grade = assessment(candidate, sources, needed, seen, [])
    conflicts = grade["conflicts"]
    supported = not (grade["unconfirmed"] or grade["conflicts"])
    steps.append(
        dict(
            model=name,
            outcome="corroborated" if supported else "review",
            reason=reason(grade),
            **grade,
        )
    )
    route["conflicts"] = sorted(conflicts)
    route["identity_conflicts"] = sorted(
        key for key in conflicts if key.split(".")[-1] in IDENTITY
    )
    # No model-only monetary fields, identifiers or rows in the decision input.
    # Preserve a tentative date for the reviewer, but an undated original
    # cannot be cleared on the strength of a guess and a note.
    draft = local.copy()
    route["suggested"] = []
    route["unsupported"] = []
    if not local["date"] and date and "date" not in conflicts:
        draft["date"] = date
        route["suggested"].append("date")
        if "date" not in sources or sources["date"]["value"] != draft["date"]:
            route["unsupported"].append("date")
    return draft, route
