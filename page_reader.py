"""Read local PDF or raster evidence. Coordinates always refer to the uploaded page.

Only the bounded field excerpts survive in the saved job. TSV word geometry is
temporary; orientation is chosen from labels, never by picking a fitting PO.
"""

import os
import re
import subprocess
import time
from collections import defaultdict

import cv2
import numpy as np
import pymupdf as fitz

import local_readers as readers

OCR_DPI = 216
MAX_TEXT = 30000
# Bounds include the cost of each Tesseract startup. Blank scans cannot run
# four 35-second attempts per page on all 16 pages.
OCR_BUDGET = 55
ANCHOR = re.compile(
    r"^(vendor id|vendor|supplier id|supplier|invoice no|invoice reference|invoice date|"
    r"issued|po|purchase order|currency|item|subtotal|net amount|tax rate|tax|"
    r"gst rate|gst amount|total|grand total)\s*:",
    re.I,
)


def original_box(box, rotation):
    """Undo the clockwise correction of the raster, in fractions of page size."""
    x0, y0, x1, y1 = box
    if rotation == 90:
        return [y0, 1 - x1, y1, 1 - x0]
    if rotation == 180:
        return [1 - x1, 1 - y1, 1 - x0, 1 - y0]
    if rotation == 270:
        return [1 - y1, x0, 1 - y0, x1]
    return list(box)


def digital_rows(page):
    content = page.get_text(
        "dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )
    for block in content["blocks"]:
        for line in block.get("lines", []):
            raw = "".join(s["text"] for s in line["spans"])
            if not raw.strip():
                continue
            # PyMuPDF reports text positions in unrotated points. Page preview
            # honours the metadata rotation, so project to that same frame.
            rect = fitz.Rect(line["bbox"]) * page.rotation_matrix
            unit = rect * page.rect.torect(fitz.Rect(0, 0, 1, 1))
            yield {"line": raw, "box": list(unit & fitz.Rect(0, 0, 1, 1))}


def ocr_rows(image, rotation, remaining, enlarged=False):
    # A single page-wide split of ink and paper stops Tesseract reinterpreting
    # the invented gray edges of a 2x scan. Never score blur on this binary
    # rendering: thresholding could make even an illegible digit look sharp.
    pixels = cv2.threshold(image, 0, 255, cv2.THRESH_OTSU)[1] if enlarged else image
    ok, png = cv2.imencode(".png", pixels)
    if not ok:
        raise ValueError("OCR image encoding")
    output = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
        input=png.tobytes(),
        capture_output=True,
        check=True,
        timeout=min(20, remaining),
        # Local OCR needs executable and language locations, not app credentials.
        env={
            **{
                k: os.environ[k]
                for k in (
                    "PATH",
                    "TESSDATA_PREFIX",
                    "TMPDIR",
                    "LANG",
                    "LC_ALL",
                    "SYSTEMROOT",
                    "LD_LIBRARY_PATH",
                    "DYLD_LIBRARY_PATH",
                )
                if k in os.environ
            },
            "OMP_THREAD_LIMIT": "1",
        },
    ).stdout.decode()
    groups = defaultdict(list)
    height, width = image.shape
    for row in output.splitlines():
        entry = row.split("\t", 11)
        if entry[0] != "5" or len(entry) != 12 or not entry[11].strip():
            continue
        x, y, w, h = map(int, entry[6:10])
        if not (0 <= x < x + w <= width and 0 <= y < y + h <= height):
            continue
        token = entry[11]
        conf = float(entry[10])
        # High OCR confidence alone does not prove a blurred number readable.
        # Compare fine edge energy with local contrast, per word, not page average.
        crop = image[y : y + h, x : x + w]
        soft = False
        if w >= 8 and h >= 8 and any(c.isdigit() for c in token):
            edges = cv2.Laplacian(crop, cv2.CV_32F)
            soft = bool(edges.var() / (crop.var() + 1) < 0.08)
        box = original_box(
            [x / width, y / height, (x + w) / width, (y + h) / height], rotation
        )
        groups[tuple(entry[1:5])].append((token, box, conf, soft))
    rows = []
    for group in groups.values():
        line = ""
        words = []
        for token, box, confidence, soft in group:
            if line:
                line += " "
            start = len(line)
            line += token
            words.append((start, len(line), box, confidence, soft))
        rows.append({"line": line, "words": words})
    return rows


def scan_dpi(page):
    """Use an integer scale for a single low-resolution page scan, not a logo.

    Rendering e.g. 144 dpi at 216 dpi resamples adjacent strokes differently
    depending on their pixel alignment. Render at native resolution, then use
    one reproducible 2x interpolation. Keep grayscale for word-level blur tests.
    """
    images = page.get_image_info()
    if len(images) == 1:
        info = images[0]
        bounds = fitz.Rect(info["bbox"])
        width, height = info["width"], info["height"]
        # The transform and bounds are in unrotated page coordinates. Skip
        # skewed, cropped or overlaid scans and bound the enlarged raster.
        if (
            bounds * page.rotation_matrix == page.rect
            and info["transform"][1:3] == (0, 0)
            and 4 * width * height <= 9_000_000
            and not page.get_text().strip()
        ):
            dpi = round(72 * width / bounds.width)
            if (
                OCR_DPI <= 2 * dpi <= 300
                and abs(height - bounds.height * dpi / 72) < 1
                and abs(width - bounds.width * dpi / 72) < 1
            ):
                return dpi
    return None


def tesseract_raster(page):
    dpi = scan_dpi(page)
    if dpi is None:
        return grayscale(page, OCR_DPI), False
    native = grayscale(page, dpi)
    return cv2.resize(
        native, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR_EXACT
    ), True


def grayscale(page, dpi):
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)


def recognise(page, deadline):
    attempts = []
    best = []
    best_score = -1
    best_turn = 0
    engine = readers.ocr_backend()
    if engine not in ("tesseract", "mobile"):
        return [], 0, [], ["Unknown OCR backend; verify against original"]
    if engine == "mobile":
        image = grayscale(page, OCR_DPI)
    else:
        image, enlarged = tesseract_raster(page)
    warnings = (
        ["PP-OCR mobile: verify regions against original"] if engine == "mobile" else []
    )
    for turn, op in [
        (0, None),
        (90, cv2.ROTATE_90_CLOCKWISE),
        (270, cv2.ROTATE_90_COUNTERCLOCKWISE),
        (180, cv2.ROTATE_180),
    ]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            warnings.append("OCR time budget exceeded")
            break
        raster = image if op is None else cv2.rotate(image, op)
        try:
            if engine == "mobile":
                rows = readers.mobile(raster, turn, remaining, original_box)
            else:
                rows = ocr_rows(raster, turn, remaining, enlarged)
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            TypeError,
            OverflowError,
            cv2.error,
        ):
            warnings.append("OCR unavailable or timed out; request a clearer scan")
            break
        found = {m[1].lower() for r in rows if (m := ANCHOR.match(r["line"]))}
        attempts.append({"rotation": turn, "anchors": len(found)})
        if len(found) > best_score:
            best, best_turn, best_score = rows, turn, len(found)
        if len(found) >= 5:
            break
    if best_score < 5:
        warnings.append("OCR orientation uncertain; verify against the original")
    return best, best_turn, attempts, warnings


def page_evidence(page, deadline):
    scan = len(page.get_text().strip()) < 45 or any(
        i["bbox"] and fitz.Rect(i["bbox"]).get_area() > page.rect.get_area() * 0.55
        for i in page.get_image_info()
    )
    if scan:
        rows, turn, tries, warnings = recognise(page, deadline)
    else:
        rows = list(digital_rows(page))
        turn, tries, warnings = 0, [], []
    body = "\n".join(r["line"] for r in rows)
    if len(body) > MAX_TEXT:
        warnings.append("Source text truncated; check complete document")
    return dict(
        page=page.number + 1,
        method="OCR" if scan else "PDF",
        route={"tesseract": "tesseract-tsv", "mobile": readers.MOBILE}.get(
            readers.ocr_backend(), "unavailable"
        )
        if scan
        else "pdf-text",
        text=body[:MAX_TEXT],
        rotation=turn,
        attempts=len(tries),
        orientations=tries,
        warnings=warnings,
        _rows=rows,
    )


def document_pages(doc, invalid):
    pages = []
    deadline = time.monotonic() + OCR_BUDGET
    for page in doc:
        if page.rect.get_area() > 2000000:
            raise invalid("Page too large. Request a standard-size PDF.")
        p = page_evidence(page, deadline)
        pages.append(p)
    # Visual fallback is local only: do not build an outbound copy of a scan.
    return pages, []


def source_for(page, row, raw, start):
    """Locate only intersecting OCR words. A digital line owns a line-level box."""
    words = [
        w for w in row.get("words", []) if w[0] < start + len(raw) and w[1] > start
    ]
    box = row.get("box")
    if words:
        rect = fitz.Rect(words[0][2])
        for w in words[1:]:
            rect |= fitz.Rect(w[2])
        box = list(rect)
    return dict(
        page=page["page"],
        line=row["line"],
        raw=raw,
        method=page["method"],
        box=box,
        confidence=round(min(w[3] for w in words), 2) if words else None,
        soft=any(w[4] for w in words),
    )
