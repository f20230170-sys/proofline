"""Document-only providers. No access to the PO register, ledger or reviewer."""

import base64
import json
import math
import os
import subprocess
from pathlib import Path

import cv2
import httpx
import pymupdf as fitz

NUEXTRACT = "numind/nuextract3:Q4_K_M"
CHAT = "http://127.0.0.1:11434/api/chat"
MOBILE = "pp-ocrv4-mobile"
VERSION = "mobile-v4-rapid-1.4.4-ort-1.24.4-review-v1"
VISION = "nuextract3-image"
TEXT = "nuextract3"
MAX_REPLY = 65536
PIXELS = 950_000


def ocr_backend():
    return os.getenv("PROOFLINE_OCR", "tesseract").lower()


def mobile(image, turn, remaining, transform):
    """Run PP-OCR in its own optional environment. Never download on request."""
    root = Path(__file__).resolve().parent
    ok, png = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Encoding failed")
    result = subprocess.run(
        [str(root / ".venv-ocr" / "bin" / "python"), "-I", str(root / "mobile_ocr.py")],
        input=png.tobytes(),
        capture_output=True,
        timeout=min(25, remaining),
        check=True,
        env={
            k: os.environ[k]
            for k in (
                "PATH",
                "TMPDIR",
                "LANG",
                "LC_ALL",
                "SYSTEMROOT",
                "LD_LIBRARY_PATH",
                "DYLD_LIBRARY_PATH",
            )
            if k in os.environ
        }
        | {
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "OPENCV_LOG_LEVEL": "ERROR",
        },
    )
    if len(result.stdout) > 1_000_000:
        raise ValueError("OCR result too large")
    lines = json.loads(result.stdout)
    if not isinstance(lines, list) or len(lines) > 1000:
        raise ValueError("Too many scan lines")
    h, w = image.shape
    rows = []
    for rec in lines:
        if not isinstance(rec, list) or len(rec) != 3:
            raise ValueError("Invalid line")
        points, line, score = rec
        if (
            not isinstance(line, str)
            or not line.strip()
            or not line.isprintable()
            or len(line) > 2048
            or type(score) not in (float, int)
            or not 0 <= score <= 1
        ):
            raise ValueError("Bad reading")
        if (
            not isinstance(points, list)
            or len(points) != 4
            or any(
                not isinstance(p, list)
                or len(p) != 2
                or any(type(n) not in (int, float) or not math.isfinite(n) for n in p)
                for p in points
            )
        ):
            raise ValueError("Invalid box")
        xs, ys = zip(*points, strict=True)
        left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
        if not (0 <= left < right <= w and 0 <= top < bottom <= h):
            raise ValueError("Out of bounds")
        area = image[int(top) : math.ceil(bottom), int(left) : math.ceil(right)]
        soft = bool(
            any(i.isdigit() for i in line)
            and cv2.Laplacian(area, cv2.CV_32F).var() / (area.var() + 1) < 0.08
        )
        box = transform([left / w, top / h, right / w, bottom / h], turn)
        # Region score and geometry, not a claim of per-character certainty.
        rows.append({"line": line, "words": [(0, len(line), box, score * 100, soft)]})
    return rows


def raster(raw, turn):
    """One preview only. Never concatenate, silently crop or persist an outbound image."""
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        if len(pdf) != 1:
            raise ValueError("Choose text for multiple pages")
        page = pdf[0]
        scale = min(1.5, (PIXELS / page.rect.get_area()) ** 0.5)
        transform = fitz.Matrix(scale, scale).prerotate(turn)
        rect = (page.rect * transform).irect
        if max(rect.width, rect.height) > 2304 or min(rect.width, rect.height) < 32:
            raise ValueError("Unsupported image dimensions")
        png = page.get_pixmap(
            matrix=transform, colorspace=fitz.csRGB, alpha=False
        ).tobytes("png")
        if len(png) > 4_000_000:
            raise ValueError("Page too large")
        return base64.b64encode(png).decode("ascii")


LABELS = {
    "po": "PO",
    "sku": "SKU",
    "description": "Description",
    "qty": "Quantity",
    "price": "Unit price",
    "net": "Net",
}


def template(fields):
    # Train no invoice-specific mappings: use the same printed labels as the template reader.
    return {
        **{label: "verbatim-string" for label in fields.values()},
        "items": [{label: "verbatim-string" for label in LABELS.values()}],
    }


def normalise(obj, fields):
    """Map a complete template back to the strict invoice contract. Never fill from master data."""

    def row(data, names):
        if not isinstance(data, dict) or set(data) != set(names.values()):
            raise ValueError("Unexpected template")
        return {key: data[label] for key, label in names.items()}

    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("items"), list)
        or len(obj["items"]) > 100
    ):
        raise ValueError("Invalid reading")
    return row({k: v for k, v in obj.items() if k != "items"}, fields) | {
        "items": [row(i, LABELS) for i in obj["items"]]
    }


def propose(text, image, schema):
    """Native NuMind template role, one non-streaming generation, no cloud lookup or redirect."""
    if (image is None) == (not text.strip()):
        raise ValueError("Choose exactly one source")
    source = {"role": "user", "content": text}
    if image is not None:
        source.update(content="", images=[image])
    body = dict(
        model=NUEXTRACT,
        messages=[
            {"role": "template", "content": json.dumps(schema, indent=4)},
            source,
        ],
        stream=False,
        think=False,
        options=dict(temperature=0, num_predict=1536, num_ctx=4096),
    )
    with httpx.Client(
        trust_env=False, follow_redirects=False, timeout=httpx.Timeout(115, connect=2)
    ) as client:
        with client.stream("POST", CHAT, json=body) as response:
            response.raise_for_status()
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > MAX_REPLY:
                    raise ValueError("Response too large")
                raw.extend(chunk)
    data = json.loads(raw)
    if (
        data.get("done") is not True
        or data.get("done_reason") != "stop"
        or data.get("model") != NUEXTRACT
    ):
        raise ValueError("Incomplete response")
    message = data["message"]
    if message.get("role") != "assistant" or message.get("tool_calls"):
        raise ValueError("Unexpected reply")

    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate key")
        return result

    parsed = json.loads(message["content"], object_pairs_hook=unique)
    counters = {
        k: data[k]
        for k in ("eval_count", "prompt_eval_count", "load_duration", "eval_duration")
        if type(data.get(k)) is int and 0 <= data[k] < 2**63
    }
    return parsed, counters
