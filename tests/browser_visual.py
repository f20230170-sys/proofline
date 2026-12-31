"""Screenshot audit against a disposable seeded local workspace."""

import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


@contextmanager
def serve():
    with tempfile.TemporaryDirectory() as directory:
        env = {
            k: os.environ[k]
            for k in ("PATH", "LANG", "TESSDATA_PREFIX", "TMPDIR")
            if k in os.environ
        }
        env.update(
            DATABASE_URL="sqlite:///" + directory + "/demo.db",
            OMP_THREAD_LIMIT="1",
            NO_PROXY="127.0.0.1",
        )
        subprocess.run(
            [
                sys.executable,
                "-c",
                """import app
app.init()
for n in range(1,17):
 p=next(app.root.glob(f'{n:02}*.pdf'))
 job=app.submit(p.read_bytes(),p.name,source='Sample')
 app.process(app.claim())
""",
            ],
            check=True,
            env=env,
        )
        with subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8302",
                "--no-access-log",
            ],
            env=env,
        ) as worker:
            try:
                for _ in range(100):
                    if worker.poll() is not None:
                        raise RuntimeError("Visual server exited")
                    try:
                        with urlopen(base, timeout=1):
                            break
                    except OSError:
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Visual server unavailable")
                yield
            finally:
                worker.terminate()


base = "http://127.0.0.1:8302"
out = Path(os.environ.get("VISUAL_OUT", "/tmp/proofline-ui"))
out.mkdir(exist_ok=True)


def check_register_and_costs(p):
    import csv
    import io

    from openpyxl import Workbook

    p.set_default_timeout(8000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(base)
    nav = p.locator("nav button")
    nav.nth(4).click()
    p.get_by_role("button", name="Add order").click()
    form = p.locator(".newOrder")
    with open("samples/procurement.csv", newline="", encoding="utf-8") as f:
        fields, row, *_ = list(csv.reader(f))
    row[3] = "PO-NEW-501"
    for key, value in zip(fields, row):
        box = form.locator("[name=" + key + "]")
        if box.evaluate("e=>e.tagName") == "SELECT":
            box.select_option(value)
        else:
            box.fill(value)
    form.get_by_role("button", name="Save order").click()
    expect(p.locator("tbody").get_by_text(row[3], exact=True)).to_have_count(1)
    p.get_by_role("button", name="Close order form").click()
    row[3] = "PO-NEW-502"
    book = Workbook()
    for values in [fields, row]:
        book.active.append(values)
    buf = io.BytesIO()
    book.save(buf)
    for i in range(2):
        p.get_by_label("Append from file").set_input_files(
            {
                "name": "import.xlsx",
                "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "buffer": buf.getvalue(),
            }
        )
        with p.expect_response("**/procurement/append") as res:
            p.locator("dialog").get_by_role("button", name="Append orders").click()
        assert res.value.json() == {"added": 1 - i, "unchanged": i}
        expect(p.locator("dialog")).to_have_count(0)
        expect(p.locator("tbody").get_by_text(row[3], exact=True)).to_have_count(1)
    p.get_by_role("button", name="Check balances").click()
    expect(p.get_by_text("Balances match")).to_be_visible()

    # Inject reported usage for the UI calculation only. No model call or saved measurement.
    def telemetry(route):
        r = route.fetch()
        data = r.json()
        data["jobs"][0]["calls"] = [
            dict(
                model="nuextract3",
                usage=dict(prompt_eval_count=1500, eval_count=235),
                status=200,
                ms=100,
            )
        ]
        data["jobs"][0]["insights"]["match"] = "abstained"
        data["jobs"][0]["insights"]["retrieval"] = "local-cosine"
        route.fulfill(response=r, json=data)

    p.route("**/overview?insights=true", telemetry)
    p.reload()
    nav.nth(6).click()
    expect(p.locator(".modelPage")).to_contain_text("1,735")
    expect(p.locator(".performanceFocus")).to_contain_text("No suggestion")
    assert "local-cosine" not in p.locator(".modelPage").inner_text()
    assert "abstained" not in p.locator(".modelPage").inner_text().lower()
    nav.nth(8).click()
    total = p.get_by_label("Total system cost")
    expect(total).to_have_value("0.347")
    p.get_by_label("Hosting and setup").fill("300")
    expect(total).to_have_value("300.347")
    p.get_by_label("Model rate").fill("400")
    expect(total).to_have_value("300.694")
    total.fill("1000")
    expect(total).to_have_value("1000")
    expect(p.locator(".roi")).to_contain_text("Manual total")
    p.get_by_role("button", name="Use token estimate").click()
    expect(total).to_have_value("300.694")
    expect(p.locator(".roi")).not_to_contain_text("Manual total")
    assert not errors, errors
    p.close()


with serve(), sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM"), args=["--no-sandbox"]
    )
    p = browser.new_page()
    p.set_default_timeout(4500)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(base)
    for w in (1440, 1280, 1024, 390):
        p.set_viewport_size({"width": w, "height": 920 if w > 600 else 844})

        def shot(key):
            p.evaluate("document.fonts.ready")
            p.wait_for_timeout(380)
            p.evaluate("window.scrollTo(0,0)")
            p.screenshot(path=out / f"{w}-{key}.png")
            overflow = p.evaluate("document.documentElement.scrollWidth - innerWidth")
            print(w, key, overflow)
            if overflow > 1:
                errors.append((key, w, overflow))

        for i in range(9):
            if w < 760:
                p.get_by_label("Show navigation").click()
            item = p.locator("nav button").nth(i)
            label = item.get_attribute("aria-label")
            item.click()
            expect(p.locator("h1")).to_have_text(label)
            if i == 0:
                p.locator(".verdict .pill").wait_for()
            expect(
                p.locator(".top button").filter(has_text="Process invoice")
            ).to_have_count(0)
            shot(i)
            if i == 4:
                expect(p.get_by_label("Replace from file")).to_be_disabled()
                expect(p.get_by_label("Append from file")).to_be_enabled()
                p.get_by_role("button", name="Add order").click()
                expect(
                    p.get_by_role("form", name="Add a purchase order")
                ).to_be_visible()
                shot("add-order")
                p.locator(".newOrder button[type=button]").first.click()
            if i == 5:
                p.get_by_role("button", name="5%", exact=True).click()
                p.get_by_role("button", name="Preview impact").click()
                expect(p.locator(".priceCard h3")).to_contain_text(
                    "decisions would change"
                )
                p.get_by_role("button", name="Reset", exact=True).first.click()
                expect(p.locator(".priceCard h3")).to_have_count(0)
                p.locator(".seg button").filter(has_text="Failed").click()
                expect(p.locator(".ruleList .PASS")).to_have_count(0)
            if i == 1:
                lab = p.get_by_role("region", name="Workflow lab")
                expect(lab.locator(".guideRows a")).to_have_count(10)
                lab.get_by_role("button", name="Order search", exact=True).click()
                expect(lab.get_by_text("21-records-destruction.pdf")).to_be_visible()
                lab.get_by_role("button", name="Queue remaining").click()
                p.get_by_role("button", name="Cancel").click()
            if i == 8:
                expect(p.locator(".coverageLine")).to_have_count(0)
                cost = p.get_by_label("Total system cost")
                expect(cost).to_have_value("")
                expect(p.locator("[data-roi]")).to_have_text("—")
                cost.fill("0")
                expect(p.locator("[data-roi]")).to_have_text("—")
                cost.fill("1000")
                expect(p.locator("[data-roi]")).to_have_text("24.0%")
                shot("scenario")
                cost.fill("2000")
                expect(p.locator("[data-roi]")).to_have_text("-38.0%")
            if i == 8:
                bench = p.get_by_role("region", name="Architecture comparison")
                dataset = p.get_by_label("Benchmark dataset")
                expect(dataset).to_have_value("dock")
                expect(bench).to_contain_text("35 approved")
                bench.evaluate("el=>el.scrollIntoView()")
                shot("dock")
                expect(bench).to_contain_text("7 of 10")
                bench.locator("summary").first.click()
                expect(bench.locator("details tbody tr")).to_have_count(10)
                if w < 600:
                    assert bench.locator(".dockScroll").evaluate_all(
                        "tables=>tables.every(t=>t.scrollWidth<=t.clientWidth)"
                    )
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                bench.locator("summary").first.click()
                dataset.select_option("harbor")
                expect(bench.locator(".poCase")).to_have_count(48)
                expect(bench).to_contain_text("21 more correct first suggestions")
                bench.evaluate("el=>el.scrollIntoView()")
                shot("harbor")
                choice = bench.get_by_label("Filter PO results")
                for idx, number in enumerate([48, 21, 0, 13, 14, 17, 40]):
                    choice.select_option(index=idx)
                    expect(bench.locator(".poCase")).to_have_count(number)
                bench.get_by_role("button", name="Clear filters").click()
                bench.get_by_label("Search PO cases").fill("HB-002")
                expect(bench.locator(".poCase")).to_have_count(1)
                bench.locator(".poCase summary").click()
                expect(bench.locator(".poLists li")).to_have_count(10)
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                with p.expect_download() as download:
                    bench.locator("a[download]").click()
                with ZipFile(download.value.path()) as packet:
                    assert len(packet.namelist()) == 51 and packet.testzip() is None
                dataset.select_option("inlet")
                expect(bench.locator(".arm")).to_have_count(4)
                expect(bench).to_contain_text("16 documents")
                expect(bench.locator(".cohorts")).to_contain_text("false approvals")
                measure = bench.get_by_label("Benchmark measure")
                measure.select_option("calls")
                expect(bench.locator(".benchBar").last).to_contain_text("16 / 16")
                bench.get_by_label("Inspect architecture").select_option("direct")
                bench.locator("summary").first.click()
                expect(bench.locator("details tbody tr")).to_have_count(16)
                bench.get_by_label("Decision mismatches only").check()
                expect(bench.locator("details tbody tr")).to_have_count(11)
                p.locator(".hybridStory").evaluate("el=>el.scrollIntoView()")
                p.wait_for_timeout(300)
                p.screenshot(path=out / f"{w}-inlet.png")
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                dataset.select_option("marlin")
                expect(measure).to_have_value("correct")
                expect(bench.locator("details").first).not_to_have_attribute("open", "")
                expect(bench.get_by_label("Inspect architecture")).to_have_value(
                    "optimised"
                )
                bench.get_by_label("Benchmark measure").select_option("tokens")
                expect(bench.locator(".benchBar").last).to_contain_text("8,364")
                bench.get_by_label("Inspect architecture").select_option("direct")
                expect(bench.locator("h3")).to_have_text("NuExtract every time")
                bench.locator(".arm").filter(has_text="Hybrid · Tesseract").click()
                expect(bench.locator("h3")).to_have_text("Hybrid · Tesseract")
                bench.evaluate("el=>el.scrollIntoView()")
                p.wait_for_timeout(300)
                p.screenshot(path=out / f"{w}-comparison.png")
                bench.locator("summary").first.click()
                bench.get_by_label("Decision mismatches only").check()
                expect(bench.locator("details tbody tr")).to_have_count(4)
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                bench.locator("summary").first.click()
                p.evaluate("window.scrollTo(0,0)")
            if w == 1440 and i == 0:
                p.get_by_label("Choose workflow").select_option(index=15)
                expect(p.locator(".verdict .pill")).to_have_text("approved")
                shot("approved")
                p.get_by_label("Choose workflow").select_option(index=9)
                expect(p.locator(".verdict .pill")).to_have_text("Needs review")
            if w == 390 and i == 1:
                p.emulate_media(reduced_motion="reduce")
                assert (
                    p.locator(".top").evaluate(
                        "el=>getComputedStyle(el.parentElement).animationName"
                    )
                    == "none"
                )
            if i == 0:
                p.get_by_role("button", name="Inspect", exact=True).click()
                p.locator(".node").first.wait_for()
                shot("inspect")
                expect(p.locator(".workflow .node")).to_have_count(16)
                expect(p.locator(".workflow .stageHint")).to_have_count(16)
                expect(p.locator(".workflow")).not_to_contain_text("Jev")
                expect(p.locator(".workflow")).not_to_contain_text("local-cosine")
                p.locator(".workflow .node").filter(has_text="Extraction").click()
                expect(p.locator("#stageInfo h3")).to_have_text("Extraction")
                p.locator(".workflow").evaluate("e=>e.scrollIntoView()")
                p.wait_for_timeout(350)
                p.screenshot(path=out / f"{w}-workflow.png")
                p.get_by_role("button", name="Replay events").click()
                expect(p.get_by_text("Recorded replay", exact=False)).to_be_visible()
                shot("replay")
                p.get_by_role("button", name="Exit replay").click()
                p.locator(".viewer img").first.wait_for()
                p.locator(".work").scroll_into_view_if_needed()
                p.evaluate("document.querySelector('.work').scrollIntoView()")
                p.screenshot(path=out / f"{w}-evidence.png")
    p.set_viewport_size({"width": 1440, "height": 920})
    p.locator("nav button").nth(1).click()
    lab = p.get_by_role("region", name="Workflow lab")
    lab.get_by_role("button", name="Order search", exact=True).click()
    lab.get_by_role("button", name="Queue remaining").click()
    p.get_by_role("button", name="Queue set", exact=True).click()
    expect(lab.get_by_role("button", name="Queue remaining (0)")).to_be_disabled(
        timeout=30000
    )
    expect(lab.get_by_role("button", name="Evidence")).to_have_count(10)
    assert not errors, errors

    check_register_and_costs(browser.new_page(viewport={"width": 1320, "height": 940}))
    browser.close()
