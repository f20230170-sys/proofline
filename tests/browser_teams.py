"""Run only against a new, local --teams demo. Never print an individual key."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generate import root  # noqa: E402

directory = json.loads(Path(os.environ["PROOFLINE_ACCESS_FILE"]).read_text())
base = os.environ.get("BASE_URL", "http://127.0.0.1:8000")
if base not in ("http://127.0.0.1:8000", "http://localhost:8000"):
    raise ValueError("Use only the local demo")
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM"), args=["--no-sandbox"]
    )
    page = browser.new_page()
    page.set_default_timeout(8500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.get_by_label("Workspace key").wait_for()
    page.wait_for_timeout(300)
    page.screenshot(path="/tmp/signin.png")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def login(name, org="north"):
        value = next(
            a["key"] for a in directory if a["org"] == org and a["user"] == name
        )
        page.get_by_label("Workspace key").fill(value)
        button("Sign in").click()
        page.get_by_text(f"{org} / {name}", exact=True).wait_for()

    def review(name):
        button("Switch user").click()
        login(name)
        page.get_by_role("button", name="Review queue").first.click()
        page.get_by_text("FL-084", exact=True).click()
        page.get_by_placeholder("Required justification").fill(
            "Synthetic review evidence"
        )

    login("maya")
    button("Process invoice").first.click()
    page.get_by_role("button", name="Order search", exact=True).click()
    page.locator(".guideRows > .bar").filter(has_text="17-transposed-letters").get_by_role(
        "button", name="Run", exact=True
    ).click()
    page.get_by_placeholder("Required justification").fill(
        "Ask supplier to confirm the order"
    )
    expect(button("Reject")).to_be_disabled()
    expect(button("Approve after checks")).to_be_disabled()
    # A confirmed PO is enough to exercise the correction path without rewriting a PDF.
    page.get_by_placeholder("Confirmed PO (optional)").fill("PO-8901")
    button("Save correction").click()
    page.get_by_role("button", name="Confirm correct", exact=True).click()
    expect(page.get_by_placeholder("Required justification")).to_have_value("")
    expect(page.get_by_text("Review history (1)")).to_be_visible()
    review("ravi")
    expect(
        page.get_by_text("Outside your approval authority", exact=False)
    ).to_be_visible()
    expect(button("Approve after checks")).to_be_disabled()
    expect(button("Reject")).to_be_enabled()
    review("asha")
    expect(button("Approve after checks")).to_be_enabled()
    button("Reject").click()
    page.get_by_role("button", name="Confirm reject", exact=True).click()
    expect(
        page.get_by_text("Synthetic review evidence", exact=True).first
    ).to_be_visible()
    button("Switch user").click()
    login("maya", "south")
    expect(page.get_by_text("No invoices here yet.", exact=True)).to_be_visible()
    button("Process invoice").first.click()
    page.locator('input[type="file"][accept=".pdf"]').set_input_files(
        {
            "name": "orders.pdf",
            "mimeType": "application/pdf",
            "buffer": next((root / "lab").glob("42-*.pdf")).read_bytes(),
        }
    )
    page.get_by_role("button", name="Submit invoice", exact=True).click()
    expect(page.get_by_text("Posted allocations", exact=True)).to_be_visible()
    for order in ("PO-7901", "PO-7902"):
        row = (
            page.locator("p")
            .filter(has_text=order)
            .filter(has_text="Qty 1" if order.endswith("1") else "Qty 2")
        )
        expect(row).to_have_count(1)
        expect(row).to_contain_text("8,200" if order.endswith("1") else "8,400")

    button("Procurement").first.click()
    expect(button("Check balances")).to_have_count(0)
    button("Switch user").click()
    login("asha", "south")
    button("Procurement").first.click()
    button("Check balances").click()
    expect(page.get_by_text("Balances match", exact=True)).to_be_visible()
    page.get_by_text("Balance breakdown", exact=True).click()
    table = page.get_by_role("table", name="Balance breakdown")
    expect(table.get_by_role("row").filter(has_text="PO-7901")).to_contain_text("32800")
    expect(table.get_by_role("row").filter(has_text="PO-7902")).to_contain_text("25200")
    expect(table.get_by_role("columnheader", name="SQL line left")).to_be_visible()
    expect(
        table.get_by_role("row").filter(has_text="PO-7901").get_by_role("cell").nth(6)
    ).to_contain_text("32800")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(button("Check balances")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    expect(
        table.get_by_role("columnheader", name="Ordered", exact=True)
    ).to_be_visible()

    # Exercise the conditional manager action without rewriting a running ledger.
    # Backend tests cover real tenant-bound confirmation on both engines.
    def older_order(route):
        response = route.fetch()
        data = response.json()
        item = data["lines"][0]
        item.update(status="UNVERIFIED", issues=["UNCONFIRMED_LEGACY"])
        data.update(status="UNVERIFIED", exceptions=1)
        route.fulfill(response=response, json=data)

    pattern = "**/procurement/reconciliation"
    page.route(pattern, older_order)
    button("Check balances").click()
    upload = page.get_by_label("Original register (CSV or XLSX)")
    expect(upload).to_be_visible()
    verify = button("Confirm matching lines")
    expect(verify).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.unroute(pattern)
    # A real import line cannot be falsely attested as a historical opening.
    upload.set_input_files(
        {"name": "bad.csv", "mimeType": "text/csv", "buffer": b"not an opening"}
    )
    expect(verify).to_be_enabled()
    verify.click()
    expect(page.get_by_role("alert")).to_contain_text("Check procurement")
    button("Check balances").click()
    expect(page.get_by_text("Balances match", exact=True)).to_be_visible()
    expect(upload).to_have_count(0)
    assert not errors, errors
    browser.close()
