"""Explicit, mutating smoke test. Only inside a fresh synthetic workspace."""

import json
import os
import sys
import time
from pathlib import Path

import httpx


def run(client, people):
    api = "/api/v1/"
    if client.get("/ready").status_code != 200:
        sys.exit("Wait for the worker heartbeat before running smoke.")
    if client.get(api + "overview").status_code != 401:
        sys.exit("Expected individual sign-in. No samples submitted.")
    makers = [p for p in people if p["role"] == "maker"]
    if len({p["org"] for p in makers}) < 2:
        sys.exit("Smoke requires two synthetic companies.")
    first = makers[0]
    second = next(p for p in makers if p["org"] != first["org"])
    headers = {"X-Workspace-Key": first["key"]}
    other = {"X-Workspace-Key": second["key"]}
    if client.get(api + "overview", headers=headers).raise_for_status().json()["jobs"]:
        sys.exit(
            "Smoke requires an empty synthetic ledger. Use another project, never reset it."
        )
    for sample, expected in [
        ["01-closing-delivery.pdf", "APPROVED"],
        ["02-ambiguous-delivery.pdf", "REVIEW"],
        ["03-implied-order.pdf", "APPROVED"],
        ["06-reissued-bill.pdf", "REJECTED"],
    ]:
        start = time.monotonic()
        res = client.post(api + "samples/" + sample, headers=headers).raise_for_status()
        url = api + "invoices/" + res.json()["id"]
        while time.monotonic() - start < 240:
            job = client.get(url, headers=headers).raise_for_status().json()
            if job["status"] not in ("QUEUED", "RUNNING"):
                break
            time.sleep(0.25)
        if job["status"] != expected or (
            expected == "APPROVED" and len(job["alloc"]) != 1
        ):
            sys.exit(f"{sample} returned {job['status']}. Check decision evidence.")
        if client.get(url, headers=other).status_code != 404:
            sys.exit("Cross-company invoice was visible")
        print(sample, expected, round(time.monotonic() - start, 2), "s", flush=True)


if __name__ == "__main__":
    if os.environ.get("PROOFLINE_DEPLOYMENT") not in {
        "lightweight",
        "recommended",
        "evaluation",
    }:
        sys.exit("Use an empty synthetic profile only.")
    with httpx.Client(
        base_url="http://127.0.0.1:8000", trust_env=False, timeout=25
    ) as http:
        run(http, json.loads(Path(os.environ["PROOFLINE_ACCESS_FILE"]).read_text()))
