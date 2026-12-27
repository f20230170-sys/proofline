"""Check recorded scenario evidence against one or more complete pytest JUnit runs."""

import csv
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def verify(plan, reports):
    with plan.open(encoding="utf-8", newline="") as source:
        scenarios = list(csv.DictReader(source))
    if [r["ID"] for r in scenarios] != [f"T{i:03}" for i in range(1, 117)]:
        raise ValueError("Expected each scenario T001 through T116 in order")
    for r in scenarios:
        if r["Status"] not in {"Passed", "Planned", "Partial"}:
            raise ValueError(f"Unknown status for {r['ID']}")
        if not r["Fixture"] or bool(r["Pytest node"]) != (r["Status"] != "Planned"):
            raise ValueError(f"Inconsistent evidence for {r['ID']}")
    for report in reports:
        passed = set()
        for case in ET.parse(report).iter("testcase"):
            if any(
                case.find(tag) is not None for tag in ("failure", "error", "skipped")
            ):
                raise ValueError(f"{report}: incomplete run at {case.get('name')}")
            path = case.get("classname").replace(".", "/") + ".py"
            passed.add(path + "::" + case.get("name"))
        missing = [
            r["ID"]
            for r in scenarios
            if r["Pytest node"] and r["Pytest node"] not in passed
        ]
        if missing:
            raise ValueError(f"{report}: missing evidence for {', '.join(missing)}")
        print(report, len(passed), "unique test cases")
    print(dict(Counter(r["Status"] for r in scenarios)))


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("Usage: python tests/check_plan.py sqlite.xml [postgres.xml]")
    verify(Path(__file__).resolve().parents[1] / "docs/test-plan.csv", sys.argv[1:])
