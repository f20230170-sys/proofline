"""Opt-in synthetic CPU compatibility probe. No downloads, cloud arms or database writes."""

import json
import os
import resource
import sys
import time

from test_routing import dated
from test_unfamiliar import form, scan

import extract
import local_readers as readers


def measure(case, raw, reader="off", ocr="tesseract"):
    os.environ.update(PROOFLINE_READER=reader, PROOFLINE_OCR=ocr)
    start = time.perf_counter()
    ex = extract.extract(raw)
    elapsed = round((time.perf_counter() - start) * 1000)
    route = ex["routing"]
    page = ex["pages"][0]
    record = dict(
        case=case,
        ms=elapsed,
        route=page["route"],
        calls=len(ex["calls"]),
        outcome=route["outcome"],
        steps=[s["outcome"] for s in route["steps"]],
        number=ex["data"]["number"] == "AZ-428",
        total=ex["data"]["total"] == "354000.00",
        conflicts=route["conflicts"],
        suggested=route.get("suggested", []),
        unsupported=route["steps"][-1].get("unconfirmed", []),
        date_match=ex["data"]["date"] == "2026-12-17",
    )
    if case == "mobile":
        record["peak_child_kib"] = resource.getrusage(
            resource.RUSAGE_CHILDREN
        ).ru_maxrss // (1024 if sys.platform == "darwin" else 1)
    if ex["calls"]:
        record["inference"] = ex["calls"][0]
    print(json.dumps(record), flush=True)
    if case == "clean":
        assert not ex["calls"] and not ex["errors"] and route["outcome"] == "local"
        return
    assert ex["errors"] and route["outcome"] == "review"
    if case == "mobile":
        assert (
            page["route"] == readers.MOBILE
            and record["number"]
            and record["total"]
            and not ex["calls"]
        )
    else:
        assert len(ex["calls"]) == 1 and not route["steps"][-1].get("failed")
        assert ex["calls"][0]["usage"]["eval_count"] > 0
        assert record["number"] and record["total"]
        assert ex["data"]["date"] == "2026-12-17"
        assert route["suggested"] == ["date"] and not route["conflicts"]
        # Printed header PO is not proof of a separate line-level order.
        assert set(record["unsupported"]) <= {"items.0.po"}


if __name__ == "__main__":
    # Optional process-tree sample for a dedicated, idle service started for this probe.
    if pid := os.getenv("PROOFLINE_PROBE_PID"):
        import atexit
        import subprocess
        import threading

        peak = [0]
        stop = threading.Event()

        def monitor():
            while not stop.is_set():
                rows = subprocess.check_output(
                    ["ps", "-axo", "pid=,ppid=,rss="], text=True
                )
                processes = [line.split() for line in rows.splitlines() if line.strip()]
                size = sum(
                    int(kib)
                    for number, parent, kib in processes
                    if number == pid or parent == pid
                )
                peak[0] = max(peak[0], size)
                stop.wait(0.15)

        t = threading.Thread(target=monitor, daemon=True)
        t.start()

        @atexit.register
        def report():
            stop.set()
            t.join()
            print(json.dumps({"peak_service_and_direct_children_kib": peak[0] or None}))

    os.environ.pop("OPENAI_API_KEY", None)
    os.environ.pop("GROQ_API_KEY", None)
    os.environ.pop("PROOFLINE_READER_BUDGET", None)
    if sys.argv[1:] == ["mobile"]:
        measure("mobile", scan(), ocr="mobile")
    elif sys.argv[1:] == ["ollama"]:
        measure("clean", form(), readers.TEXT)
        measure("text", dated(), readers.TEXT)
        measure("image", dated(), readers.VISION)
    else:
        sys.exit("Choose mobile or ollama")
