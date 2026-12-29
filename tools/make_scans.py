"""Rebuild five synthetic, image-only teaching PDFs with python -m tools.make_scans."""

import io
from pathlib import Path

import pymupdf
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from generate import pdf

DEST = Path(__file__).resolve().parents[1] / "samples" / "scans"


def make(n, slug):
    laptop = n == 47
    qty = n - 40
    raw = pdf(
        v="V001" if laptop else "V006",
        po="" if laptop else "PO-606",
        no=f"SCAN-{n}",
        day=f"2026-12-{n - 30}",
        items=["? | Latitude 5430 Notebook | 1 | 50000 | 50000"]
        if laptop
        else [f"BOX | Shipping box | {qty} | 100 | {qty * 100}"],
        net=50000 if laptop else qty * 100,
    )
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY)
    page = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    # A localised patch of lost focus erases a critical value in each copy.
    box = {
        43: (113, 230, 224, 249),
        44: (102, 207, 218, 225),
        45: (359, 626, 487, 646),
        46: (113, 230, 224, 249),
        47: (102, 207, 218, 225),
    }[n]
    rect = tuple(2 * x for x in box)
    page.paste(page.crop(rect).filter(ImageFilter.GaussianBlur(12)), rect)
    if n == 44:
        page = ImageOps.colorize(page, "#666666", "#e9e7dd").convert("L")
    elif n == 45:
        page = page.resize((695, 983)).resize(page.size)
    elif n == 46:
        page = page.rotate(2.4, resample=Image.Resampling.BICUBIC, fillcolor=195)
    elif n == 47:
        page = ImageEnhance.Contrast(page).enhance(0.8)
    page = page.filter(
        ImageFilter.GaussianBlur({43: 1.28, 44: 1.0, 45: 0.9, 46: 1.1, 47: 0.55}[n])
    )
    jpg = io.BytesIO()
    page.save(jpg, format="JPEG", quality=17 if n == 45 else 80, optimize=True)
    with pymupdf.open() as out:
        p = out.new_page(width=595, height=842)
        p.insert_image(p.rect, stream=jpg.getvalue())
        out.save(DEST / f"{n}-{slug}.pdf", no_new_id=True)


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True)
    for i, key in enumerate(
        ("blur", "faded", "compressed", "skew", "blur-implied"), 43
    ):
        make(i, key)
