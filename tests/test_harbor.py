"""Recorded Harbor evidence, no checkpoints or hosted inference in CI."""

import csv
import json
from io import StringIO
from zipfile import ZipFile

import pytest

from comparison.harbor.__main__ import BUNDLE, DATA, export, validate
from evaluation.corpus import digest


def test_recorded_retrieval():
    report = json.loads(DATA.read_text())
    validate(report)
    cases = report["cases"]
    assert len(cases) == len({c["target"] for c in cases}) == 48
    for arm, first, five in [("rules", 14, 31), ("hybrid", 35, 48)]:
        assert sum(c[arm]["shown"][0] == c["target"] for c in cases) == first
        assert sum(c["target"] in c[arm]["shown"] for c in cases) == five
        assert sum(c[arm]["status"] == "APPROVED" for c in cases) == 8
        assert all(c[arm]["status"] == c["expected"] for c in cases)
    assert (
        sum(
            c["target"] != c["rules"]["shown"][0]
            and c["target"] == c["hybrid"]["shown"][0]
            for c in cases
        )
        == 21
    )


def test_offline_packet(tmp_path):
    report = json.loads(DATA.read_text())
    packet = tmp_path / "packet.zip"
    export(report, packet)
    with ZipFile(BUNDLE) as saved, ZipFile(packet) as regenerated:
        assert saved.testzip() is None
        assert len(saved.namelist()) == 51
        assert saved.namelist() == regenerated.namelist()
        for name in saved.namelist():
            assert saved.read(name) == regenerated.read(name)
        rows = list(csv.DictReader(StringIO(saved.read("results.csv").decode())))
        for row, case in zip(rows, report["cases"], strict=True):
            pdf = saved.read(f"invoices/{case['id']}.pdf")
            assert digest(pdf) == case["digest"]
            assert case["target"].encode() not in pdf
            assert row["target"] == case["target"]
            for arm in ("rules", "hybrid"):
                assert row[f"{arm}_top5"].split() == case[arm]["shown"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("backend", "fuzzy"),
        ("calls", []),
        ("pool", 7),
        ("calls", [["GLiNER2.5-Decide", "timeout"]]),
        ("ms", 0),
        ("shown", ["PO-4101"] * 5),
    ],
)
def test_incomplete_replay_is_not_scored(field, value):
    report = json.loads(DATA.read_text())
    report["cases"][0]["hybrid"][field] = value
    with pytest.raises(ValueError):
        validate(report)


def test_changed_target_or_missing_invoice_is_not_scored():
    report = json.loads(DATA.read_text())
    report["cases"][0]["target"] = report["cases"][1]["target"]
    with pytest.raises(ValueError):
        validate(report)
    report["cases"].pop()
    with pytest.raises(ValueError):
        validate(report)
