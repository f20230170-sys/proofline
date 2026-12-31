import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger_factory import pdf  # noqa: E402
from test_unfamiliar import form, scan  # noqa: E402

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM"), args=["--no-sandbox"]
    )
    page = browser.new_page(viewport={"width": 1360, "height": 910})
    page.on("pageerror", lambda e: print(e))
    page.set_default_timeout(12000)
    page.goto(os.getenv("BASE_URL", "http://127.0.0.1:8301"))
    page.get_by_text("Process sample").click()
    page.get_by_text("All checks passed.", exact=False).first.wait_for()
    summary = page.locator("details.validation > summary")
    expect(summary).to_contain_text("0 failed · 1 skipped · 29 passed")
    summary.click()
    expect(page.locator("details.validation [data-rule]")).to_have_count(30)
    history = page.locator('[data-rule="R26"]')
    history.locator("summary").click()
    expect(history).to_contain_text("Fewer than 5")
    expect(page.locator('[data-rule="R30"]')).to_have_attribute("data-outcome", "PASS")
    summary.click()
    page.get_by_text("Extraction evidence", exact=True).click()
    page.get_by_text(
        "Standard field checks · Source checks complete", exact=True
    ).wait_for()
    page.wait_for_timeout(900)
    page.locator('.structured .fact[aria-label^="Total "]').click()
    page.wait_for_timeout(1050)
    page.screenshot(path="/tmp/detail.png")
    page.get_by_text("Overview", exact=True).first.click()
    page.wait_for_timeout(400)
    page.screenshot(path="/tmp/overview.png")
    for name in [
        "Review queue",
        "Procurement",
        "Business rules",
        "AI performance",
        "Policy simulator",
    ]:
        page.get_by_role("button", name=name).first.click()
        page.locator("h1").get_by_text(name).first.wait_for()
    page.get_by_role("button", name="Business rules").first.click()
    page.get_by_label("Question", exact=True).fill("unit price")
    page.get_by_label("Effective date", exact=True).fill("2026-12-12")
    page.get_by_role("button", name="Find clauses").click()
    expect(page.locator(".clause").first).to_contain_text("R16")
    page.get_by_role("button", name="Policy simulator").first.click()
    page.get_by_text("Replay historical decisions").click()
    page.locator("section .pill").first.wait_for()
    page.get_by_role("button", name="Process invoice").first.click()
    page.get_by_role("button", name="Core sequences", exact=True).click()
    page.locator(".guideRows > .bar").filter(has_text="07-price-variance").get_by_role(
        "button", name="Run", exact=True
    ).click()
    page.get_by_placeholder("Required justification").fill("Issued amount is incorrect")
    page.get_by_role("button", name="Reject", exact=True).click()
    page.get_by_role("button", name="Confirm reject", exact=True).click()
    page.get_by_text("Issued amount is incorrect", exact=True).first.wait_for()
    page.get_by_role("button", name="Process invoice").first.click()
    page.get_by_role("button", name="Core sequences", exact=True).click()
    page.locator(".guideRows > .bar").filter(
        has_text="08-separate-receipt"
    ).get_by_role("button", name="Run", exact=True).click()
    page.get_by_text("All checks passed.", exact=False).first.wait_for()
    page.get_by_role("button", name="Process invoice").first.click()
    page.get_by_role("button", name="Core sequences", exact=True).click()
    page.locator(".guideRows > .bar").filter(has_text="02-ambiguous").get_by_role(
        "button", name="Run", exact=True
    ).click()
    page.get_by_placeholder("Required justification").wait_for()
    source = page.get_by_role("region", name="Policy citations")
    expect(source).to_contain_text("AP-01 v1")
    source.get_by_text("View source edition").first.click()
    expect(source.locator(".quoted").first).to_contain_text("Confirm an open order")
    page.get_by_role("button", name="Review queue").first.click()
    page.get_by_text("OS-114", exact=True).wait_for()
    banner = page.get_by_role("region", name="Review deadlines")
    expect(banner).to_contain_text("due within 24h")
    expect(banner).to_contain_text("No active discounts in open reviews")
    expect(page.get_by_role("columnheader", name="Review by · IST")).to_be_visible()
    expect(page.locator("tr").filter(has_text="OS-114")).to_contain_text("Net due date")
    page.get_by_text("Overview", exact=True).first.click()
    page.wait_for_timeout(600)
    page.screenshot(path="/tmp/overview.png")
    # A reviewer note can confirm OCR, but not authorise an unmatched charge.
    page.get_by_role("button", name="Process invoice").first.click()
    page.locator('input[type="file"][accept=".pdf"]').set_input_files(
        {
            "name": "extra.pdf",
            "mimeType": "application/pdf",
            "buffer": pdf(
                no="EXTRA-1",
                v="V026",
                vendor_name="Sora Ceramics",
                po="PO-8601",
                items=["MUG | Stoneware mug | 1 | 360 | 360"],
                net=360,
                extra="Shipping: 99",
            ),
        }
    )
    page.get_by_role("button", name="Submit invoice", exact=True).click()
    page.get_by_text("R21 · Other charges", exact=True).wait_for()
    page.get_by_placeholder("Required justification").fill(
        "Checked against supplier invoice"
    )
    expect(page.get_by_role("button", name="Verify & recheck")).to_be_disabled()
    expect(
        page.get_by_role("button", name="Record clarification request")
    ).to_be_enabled()
    page.get_by_role("button", name="Reject", exact=True).click()
    page.get_by_role("button", name="Confirm reject", exact=True).click()
    page.get_by_text("Checked against supplier invoice", exact=True).first.wait_for()
    # Confirm the reviewer can inspect original pixels and see why a different
    # layout or damaged image was held. Do not confirm or spend on either one.
    # The scanned document must complete OCR before the correction is visible.
    for example, label, wait_ms in [
        (scan(180, blur=6), "OCR · corrected 180° clockwise", 60_000),
        (form(moved=True, total="3,54,000.00"), "Verify changed layout", 12_000),
    ]:
        page.get_by_role("button", name="Process invoice").first.click()
        page.locator('input[type="file"][accept=".pdf"]').set_input_files(
            {
                "name": "development.pdf",
                "mimeType": "application/pdf",
                "buffer": example,
            }
        )
        page.get_by_role("button", name="Submit invoice", exact=True).click()
        page.get_by_text(label, exact=False).first.wait_for(timeout=wait_ms)
        page.get_by_placeholder("Required justification").wait_for()
        page.get_by_text(
            "Standard field checks · Reader unavailable · check the document",
            exact=True,
        ).wait_for()
        page.get_by_text(
            "fields supported by the document", exact=False
        ).first.wait_for()
        if "OCR" in label:
            page.get_by_text("OCR ", exact=False).first.wait_for()
        else:
            page.get_by_role(
                "button", name="Grand total: 3,54,000.00", exact=False
            ).first.click()
            expect(page.locator("#page-preview")).to_be_visible()
    page.get_by_role("button", name="Process invoice").first.click()
    page.locator('input[type="file"][accept=".pdf"]').set_input_files(
        {
            "name": "conflict.pdf",
            "mimeType": "application/pdf",
            "buffer": pdf(
                no="ORDER-CONFLICT",
                v="V048",
                vendor_name="Clearwave IT",
                line_orders=True,
                po="PO-7901",
                items=[
                    "PO-7901 | RTR | Edge router | 1 | 8200 | 8200",
                    "PO-7902 | SWT | Network switch | 2 | 4200 | 8400",
                ],
                net=16600,
            ),
        }
    )
    page.get_by_role("button", name="Submit invoice", exact=True).click()
    page.get_by_placeholder("Required justification").fill(
        "Compare both order references"
    )
    expect(page.get_by_text("Check each line against", exact=False)).to_be_visible()
    expect(page.get_by_placeholder("Confirmed PO (optional)")).to_have_count(0)
    expect(page.get_by_role("button", name="Verify & recheck")).to_be_disabled()
    # A response can disappear after the server has committed every sibling.
    # Only the retry receipt should be needed to find both independent decisions.
    page.get_by_role("button", name="Process invoice").first.click()

    def lose_response(route):
        response = route.fetch()
        assert response.status == 202
        route.abort()

    page.route("**/api/v1/invoices/batch", lose_response, times=1)
    part = (
        Path(__file__).resolve().parents[1] / "samples" / "12-first-delivery.pdf"
    ).read_bytes()
    doc = {"name": "repeated.pdf", "mimeType": "application/pdf", "buffer": part}
    invalid = {**doc, "name": "wrong.pdf", "buffer": b"not a document"}
    page.locator('input[type="file"][accept=".pdf"]').set_input_files(
        [doc, invalid, doc]
    )
    page.get_by_role("button", name="Submit batch", exact=True).click()
    receipt = page.get_by_role("region", name="Batch results")
    receipt.get_by_role("button", name="Retry same batch").click()
    expect(receipt.get_by_text("Original job", exact=False)).to_have_count(2)
    expect(receipt.get_by_text("Not accepted")).to_have_count(1)
    expect(receipt.get_by_text("Expected PDF", exact=False)).to_have_count(1)
    expect(receipt.get_by_text("approved", exact=True)).to_be_visible(timeout=12000)
    expect(receipt.get_by_text("rejected", exact=True)).to_be_visible(timeout=12000)
    expect(receipt.get_by_role("button", name="Inspect file")).to_have_count(2)
    page.set_viewport_size({"width": 390, "height": 844})
    expect(receipt).to_be_visible()
    assert receipt.evaluate("(el) => el.scrollWidth <= el.clientWidth")
    receipt.get_by_role("button", name="Inspect file 1: repeated.pdf").click()
    expect(page.get_by_role("heading", name="repeated.pdf")).to_be_visible()
    # Move a clock-relative synthetic invoice into review regardless of demo day.
    page.get_by_label("Show navigation").click()
    page.get_by_role("button", name="Process invoice").first.click()
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    held = pdf(
        v="V026",
        vendor_name="Sora Ceramics",
        no="TIMING-42",
        po="PO-8601",
        items=["MUG | Stoneware mug | 2 | 350 | 700"],
        net=700,
        day=str(today),
        terms="1.5%/10, Net 30",
    )
    page.locator('input[type="file"][accept=".pdf"]').set_input_files(
        {"name": "terms.pdf", "mimeType": "application/pdf", "buffer": held}
    )
    page.get_by_role("button", name="Submit invoice", exact=True).click()
    expect(page.get_by_text("Potential saving: INR 12.39", exact=False)).to_be_visible()
    page.get_by_text("Supplier frequency", exact=False).first.click()
    expect(
        page.get_by_text("Need at least 8 prior invoices", exact=False)
    ).to_be_visible()
    page.get_by_label("Show navigation").click()
    page.get_by_role("button", name="Review queue").first.click()
    expect(banner).to_contain_text("INR 12.39")
    expect(page.locator("tr").filter(has_text="TIMING-42")).to_contain_text(
        "1.5% of gross INR 826.00"
    )
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    browser.close()
