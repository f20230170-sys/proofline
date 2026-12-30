"""Build the small chart input from a complete, pinned two-arm run."""

import json
from collections import Counter
from pathlib import Path

from comparison.report import source_digest, suite

folder = Path(__file__).parent


def compact(data):
    manifest, gold, _ = suite("dock")
    if (
        data["manifest"] != manifest
        or data["source"] != source_digest("dock")
        or [run["arm"] for run in data["runs"]] != ["control", "optimised"]
    ):
        raise ValueError("Expected both arms on the pinned Dock register and invoices")
    runs = []
    for run in data["runs"]:
        cases = run["cases"]
        if run["issues"] or len(cases) != 60:
            raise ValueError("Incomplete run; do not replace the snapshot")
        hits = []
        for row, label in zip(cases, gold, strict=True):
            if (row["case"], row["expected"]) != (label["case"], label["decision"]):
                raise ValueError("Case or intention changed")
            target = label["orders"]
            if not row["search"]["pool"] or not target or row["expected"] == "REJECTED":
                continue
            shown = row["search"]["shown"]
            hits.append(
                dict(
                    id=row["case"],
                    target=target,
                    first=next(iter(shown), None),
                    rank=shown.index(target) + 1 if target in shown else None,
                )
            )
        decisions = Counter(x["actual"] for x in cases)
        runs.append(
            dict(
                **{
                    k: run[k]
                    for k in (
                        "arm",
                        "correct",
                        "n",
                        "possible",
                        "fields",
                        "medianMs",
                        "p95Ms",
                        "tokens",
                        "calls",
                        "apiUsd",
                        "negative",
                        "falseApprovals",
                    )
                },
                approved=decisions["APPROVED"],
                review=decisions["REVIEW"],
                rejected=decisions["REJECTED"],
                routes=[x["case"] for x in cases if x["calls"]],
                top=sum(x["rank"] == 1 for x in hits),
                hits=hits,
            )
        )
    if [x["id"] for x in runs[0]["hits"]] != [x["id"] for x in runs[1]["hits"]]:
        raise ValueError("Different search cohorts; compare coverage before ranking")
    return dict(manifest=manifest, runs=runs)


if __name__ == "__main__":
    result = compact(json.loads((folder / "measured.json").read_text()))
    (folder.parents[1] / "web/src/data/dock.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
