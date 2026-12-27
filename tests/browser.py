import os

from playwright.sync_api import sync_playwright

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
    page.wait_for_timeout(900)
    page.get_by_text("Total: 354000.00", exact=False).first.click()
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
    page.get_by_text("Replay historical decisions").click()
    page.locator("section .pill").first.wait_for()
    page.get_by_role("button", name="Process invoice").first.click()
    page.locator(".sample").filter(has_text="07-discrepancy").get_by_text("Run").click()
    page.get_by_placeholder("Required justification").fill("Issued amount is incorrect")
    page.get_by_role("button", name="Reject", exact=True).click()
    page.get_by_text("Issued amount is incorrect", exact=True).first.wait_for()
    page.get_by_role("button", name="Process invoice").first.click()
    page.locator(".sample").filter(has_text="08-correction").get_by_text("Run").click()
    page.get_by_text("Prior rejected version linked", exact=True).wait_for()
    page.get_by_text("All checks passed.", exact=False).first.wait_for()
    page.get_by_role("button", name="Process invoice").first.click()
    page.locator(".sample").filter(has_text="02-ambiguous").get_by_text("Run").click()
    page.get_by_placeholder("Required justification").wait_for()
    page.get_by_role("button", name="Review queue").first.click()
    page.get_by_text("INV-506", exact=True).wait_for()
    page.get_by_text("Overview", exact=True).first.click()
    page.wait_for_timeout(600)
    page.screenshot(path="/tmp/overview.png")
    browser.close()
