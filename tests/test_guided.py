"""Run the teaching set through the normal queue, with providers disabled."""

import pytest
from fastapi import HTTPException

import app


def test_teaching_set(store):
    docs = app.overview(True)["guides"]
    assert len(docs) == 84
    assert len({app.guided_document(x["file"]).body for x in docs}) == 80
    for fn in (app.sample, app.guided_document):
        with pytest.raises(HTTPException) as error:
            fn("../AGENTS.md")
        assert error.value.status_code == 404
    jobs = {}
    for d in docs[:26]:
        name = d["file"]
        job = app.sample(name)["id"]
        app.process(app.claim())
        jobs[int(name[:2])] = job
    rows = {x["id"]: x for x in app.overview(True)["jobs"]}
    for i, j in jobs.items():
        row = rows[j]
        assert row["source"] == "Sample" and row["status"] in {
            "REVIEW",
            "APPROVED",
            "REJECTED",
        }
        if i in (17, 18, 20, 21, 22, 25, 26, 27, 30, 31, 33, 34, 35, 36, 37, 38, 41):
            assert row["status"] == "REVIEW", i
        assert not row["insights"]["semantic_citations"]
        assert row["insights"]["citations"] == len(
            app.detail(j)["policy_evidence"]["citations"]
        )
    assert rows[jobs[30]]["insights"]["citations"]
    assert rows[jobs[39]]["insights"]["ocr"]
    assert rows[jobs[23]]["insights"]["retrieval"] == "fuzzy"
    assert rows[jobs[40]]["status"] == "APPROVED"


def test_guide_cache_does_not_grant_payment(store):
    for expected in ("APPROVED", "REJECTED"):
        j = app.sample("42-repeat.pdf")["id"]
        app.process(app.claim())
        assert app.detail(j)["status"] == expected
    assert next(x for x in app.overview(True)["jobs"] if x["id"] == j)["cached"]


def test_damaged_scans(store):
    for d in app.overview(True)["guides"][26:32]:
        name = d["file"]
        job = app.sample(name)["id"]
        app.process(app.claim())
        result = app.detail(job)
        assert result["ex"]["pages"][0]["method"] == "OCR"
        if name.startswith("48-"):
            assert result["ex"]["data"]["po"] == ""
        else:
            assert result["status"] == "REVIEW"
