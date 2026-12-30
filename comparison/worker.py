"""One arm per disposable process. No gold labels or application credentials."""

import csv
import json
import os
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from evaluation.corpus import digest, render

ROOT = Path(__file__).parent
ARMS = ("control", "direct", "mobile", "optimised")


SUITES = {
    "dock": ("Dock 60 v1", "D", 60, (9, 43, 44, 45, 46, 47)),
    "marlin": ("Marlin v1", "M", 15, (7, 15)),
    "inlet": ("Inlet v2", "I", 16, (6, 14)),
}


def folder(dataset):
    if dataset not in SUITES:
        raise ValueError("Unknown comparison suite")
    return ROOT if dataset == "marlin" else ROOT / dataset


def inputs(dataset="marlin"):
    root = folder(dataset)
    if dataset == "dock":
        samples = ROOT.parent / "samples"
        docs = sorted(samples.rglob("*.pdf"))
        if [int(p.name[:2]) for p in docs] != list(range(1, 61)):
            raise ValueError("Dock requires 60 PDFs in sequence")
        with (samples / "procurement.csv").open() as stream:
            return [p.read_bytes() for p in docs], list(csv.reader(stream))
    import pymupdf

    pages = (root / "invoices.txt").read_text().strip().split("\n---\n")
    orders = list(csv.reader((root / "orders.csv").read_text().splitlines()))
    pdfs = list(map(render, pages))
    for page in SUITES[dataset][3]:
        idx = page - 1
        with (
            pymupdf.open(stream=pdfs[idx], filetype="pdf") as src,
            pymupdf.open() as scan,
        ):
            image = src[0].get_pixmap(dpi=216)
            scan.new_page(width=595, height=842).insert_image(src[0].rect, pixmap=image)
            pdfs[idx] = scan.tobytes(no_new_id=True, deflate=True)
    return pdfs, orders


def direct(local, sources, signals, providers, propose):
    """Always request one proposal. Only exact source agreement can pass through."""
    from routing import canonical, cascade, flatten

    _, route = cascade(local, sources, signals, (), propose)
    step = {"model": "nuextract3", "outcome": "review"}
    route["steps"].append(step)
    try:
        candidate = propose(0, providers[0])
    except Exception:
        step["failed"] = True
        route["outcome"] = "review"
        return local, route

    def values(x):
        return {
            k: canonical(k, v, x["currency"])
            for k, v in flatten(x).items()
            if v.strip()
        }

    if values(candidate) != values(local) or route["outcome"] != "local":
        route["outcome"] = "review"
    else:
        step["outcome"] = route["outcome"] = "corroborated"
    return local, route


def monitor(stop, peak):
    import psutil

    roots = [psutil.Process()]
    if os.getenv("PROOFLINE_PROBE_PID"):
        roots.append(psutil.Process(int(os.environ["PROOFLINE_PROBE_PID"])))
    while not stop.is_set():
        try:
            processes = {
                p for root in roots for p in [root, *root.children(recursive=True)]
            }
            peak.append(sum(p.memory_info().rss for p in processes))
        except psutil.Error:
            pass
        stop.wait(0.2)


def run(arm, tmp, dataset="marlin"):
    if arm not in ARMS or "app" in sys.modules:
        raise ValueError("Standalone worker only")
    hybrid = arm in ("mobile", "optimised")
    os.environ.update(
        DATABASE_URL="sqlite:///" + tmp + "/demo.db",
        PROOFLINE_READER="off" if arm == "control" else "nuextract3",
        PROOFLINE_OCR="mobile" if arm == "mobile" else "tesseract",
        EMBEDDINGS="1" if hybrid else "0",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
    )
    if not hybrid:
        os.environ.pop("PROOFLINE_DECIDE_DIR", None)
        os.environ.pop("PROOFLINE_BGE_DIR", None)
    import app
    import extract
    from routing import cascade

    pdfs, orders = inputs(dataset)
    app.init()
    with app.db.begin() as c:
        app.lock(c)
        app.register(c, orders[1:], orders[0])
    observations = []
    for i, pdf in enumerate(pdfs, 1):
        proposals = []

        def record(local, sources, signals, providers, propose):
            def capture(*args):
                candidate = propose(*args)
                proposals.append(candidate)
                return candidate

            return (direct if arm == "direct" else cascade)(
                local, sources, signals, providers, capture
            )

        start = time.perf_counter()
        with patch.object(extract, "cascade", record):
            job = app.submit(pdf, "invoice.pdf")
            claim = app.claim()
            if not claim or claim.id != job:
                raise RuntimeError("Unexpected job")
            app.process(claim)
            row = app.detail(job)
        ms = round((time.perf_counter() - start) * 1000, 2)
        ex = row.get("ex") or {}
        if row["digest"] != digest(pdf) or ex.get("cached"):
            raise ValueError("Different input or cache hit")
        result = dict(
            case=f"{SUITES[dataset][1]}{i}",
            digest=row["digest"],
            decision=row["status"],
            ms=ms,
            data=ex.get("data", {}),
            proposal=proposals[0] if proposals else None,
            checks=row["checks"],
            calls=ex.get("calls", []),
            routes=[p.get("route") for p in ex.get("pages", [])],
            match=ex.get("routing", {}).get("matching", {}).get("backend"),
            failed=any(s.get("failed") for s in ex.get("routing", {}).get("steps", [])),
        )
        if dataset == "dock":
            info = ex.get("routing", {}).get("matching", {})
            result["search"] = dict(
                outcome=info.get("outcome"),
                pool=info.get("eligible", 0),
                offered=[x["po"] for x in info.get("shortlist", [])],
                shown=[x["po"] for x in ex.get("candidates", [])],
            )
        observations.append(result)
        print(
            arm,
            i,
            result["decision"],
            ms,
            result["routes"],
            [(v.get("model"), v.get("status")) for v in result["calls"]],
            file=sys.stderr,
            flush=True,
        )
    app.db.dispose()
    return observations


if __name__ == "__main__":
    for k in list(os.environ):
        if k not in {
            "PATH",
            "LANG",
            "LC_ALL",
            "TMPDIR",
            "TESSDATA_PREFIX",
            "PROOFLINE_DECIDE_DIR",
            "PROOFLINE_BGE_DIR",
            "PROOFLINE_PROBE_PID",
            "OMP_THREAD_LIMIT",
        }:
            del os.environ[k]
    stop = threading.Event()
    peak = []
    t = threading.Thread(target=monitor, args=(stop, peak), daemon=True)
    with TemporaryDirectory() as tmp:
        t.start()
        rows = run(sys.argv[1], tmp, sys.argv[2] if len(sys.argv) > 2 else "marlin")
        stop.set()
        t.join()
        print(
            json.dumps(dict(arm=sys.argv[1], rows=rows, peak=max(peak, default=None)))
        )
