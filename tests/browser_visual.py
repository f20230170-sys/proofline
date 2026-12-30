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
            shot(i)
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
                expect(p.locator("[data-roi]")).to_have_text("—")
                cost = p.get_by_label("Total system cost")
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
                bench.locator("summary").click()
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
                expect(p.locator(".workflow .node")).to_have_count(17)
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
    browser.close()
