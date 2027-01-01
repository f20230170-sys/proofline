"""Bound work on untrusted demo PDFs outside the ASGI/worker process.

This is resource containment, not a VM sandbox. No database connection,
reader key, model configuration or network URL is passed to the parser.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def run(raw, page=0, source=None, original=None):
    from extract import InvalidDocument

    if page and not 1 <= page <= 16:
        raise InvalidDocument("Preview unavailable")
    # Never pass request or document strings on the command line or in logs.
    if not _slots.acquire(blocking=not page):
        raise InvalidDocument("PDF reader busy")
    try:
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), str(page)],
            input=json.dumps([source, original]).encode() + b"\n" + raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=16 if page else 80,
            check=True,
            env={
                "PATH": os.defpath,
                "HOME": "/tmp",
                "LANG": "C.UTF-8",
                "OMP_THREAD_LIMIT": "1",
                "OMP_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1",
            },
        ).stdout
        if page:
            if not result.startswith(b"\x89PNG"):
                raise ValueError()
            return result
        return json.loads(result)
    except (subprocess.SubprocessError, ValueError, OSError):
        raise InvalidDocument(
            "Cannot read this PDF. Use an unprotected 1–16 page test invoice."
        ) from None
    finally:
        _slots.release()


if __name__ != "__main__":
    from threading import BoundedSemaphore

    _slots = BoundedSemaphore(2)


def child():
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (2_000_000_000, 2_000_000_000))
    resource.setrlimit(resource.RLIMIT_CPU, (65, 67))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16_000_000, 16_000_000))
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
    import pymupdf as fitz

    page = int(sys.argv[1])
    source, original = json.loads(sys.stdin.buffer.readline(65536))
    raw = sys.stdin.buffer.read(12_000_001)
    if not 1 <= len(raw) <= 12_000_000:
        raise ValueError()
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    with fitz.open(stream=raw, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= 16 or doc.embfile_count():
            raise ValueError()
        if not page:
            from page_reader import document_pages

            pages, _ = document_pages(doc, ValueError)
            if any(len(p["_rows"]) > 4000 for p in pages):
                raise ValueError()
            result = json.dumps([pages, []], allow_nan=False).encode()
            if len(result) > 6_000_000:
                raise ValueError()
        else:
            if not 1 <= page <= len(doc):
                raise ValueError()
            p = doc[page - 1]
            if max(p.rect.width, p.rect.height) > 4000 or p.rect.get_area() > 2000000:
                raise ValueError()
            if source and source["page"] == page and source.get("box"):
                unit = fitz.Rect(0, 0, 1, 1)
                rect = (
                    fitz.Rect(source["box"]) * unit.torect(p.rect) * p.derotation_matrix
                )
                if not rect.is_empty:
                    mark = p.add_rect_annot(rect)
                    mark.set_colors(stroke=(0.8, 0.44, 0), fill=(1, 0.85, 0.12))
                    mark.set_opacity(0.38)
                    mark.update()
            elif original and original[0] == page:
                for rect in p.search_for(original[1])[:100]:
                    p.add_highlight_annot(rect)
            result = p.get_pixmap(dpi=110).tobytes()
    sys.stdout.buffer.write(result)


if __name__ == "__main__":
    child()
