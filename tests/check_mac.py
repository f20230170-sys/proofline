"""Opt-in laptop smoke test. Only a synthetic fixture and the temporary pytest ledger."""

import re
import shutil
import time

import cv2
import pymupdf
import pytest
from fastapi.testclient import TestClient

import app
from generate import root
from page_reader import tesseract_raster


@pytest.mark.parametrize("store", ["dock"], indirect=True)
def test_local_stack(store):
    print(f"Free disk: {shutil.disk_usage('.').free / 2**30:.1f} GiB")
    assert store.dialect.name == "sqlite"
    assert not app.reader_chain()
    with pymupdf.open(
        stream=(root / "09-flatbed-scan.pdf").read_bytes(), filetype="pdf"
    ) as doc:
        image, doubled = tesseract_raster(doc[0])
        print(
            f"PyMuPDF {pymupdf.__version__}, OpenCV {cv2.__version__}, "
            f"scan 09: {image.shape}, doubled={doubled}"
        )
    # Run the real ASGI lifespan, worker and UI against a throwaway store.
    # No need to stop an existing demo or expose a public listening socket.
    with TestClient(app.app) as client:
        assert client.get("/health").json() == {"database": "sqlite", "status": "ok"}
        home = client.get("/")
        home.raise_for_status()
        scripts = re.findall(r'src="(/assets/[^"]+\.js)"', home.text)
        assert scripts, "React bundle missing: rebuild web/dist"
        for path in scripts:
            client.get(path).raise_for_status()
        print("UI assets, API and temporary SQLite ledger: OK")
        ticket = client.post("/api/v1/samples/09-flatbed-scan.pdf")
        ticket.raise_for_status()
        url = "/api/v1/invoices/" + ticket.json()["id"]
        end = time.monotonic() + 70
        while True:
            result = client.get(url)
            result.raise_for_status()
            job = result.json()
            if job["status"] not in ("QUEUED", "RUNNING"):
                break
            assert time.monotonic() < end, "Local worker timed out"
            time.sleep(0.25)
        ex = job.get("ex") or {}
        vendor = ex.get("sources", {}).get("vendor", {})
        print(
            "09 vendor:",
            {k: vendor.get(k) for k in ("raw", "value", "confidence", "soft")},
        )
        print(
            "09:", job["status"], job.get("reason"), "allocations:", len(job["alloc"])
        )
        assert job["status"] == "APPROVED" and len(job["alloc"]) == 1, (
            "Clean scan was not released exactly once. Keep the hold; see "
            "docs/LOCAL_READING.md#mac-scan-check"
        )
        assert not ex["calls"] and ex["pages"][0]["method"] == "OCR"
