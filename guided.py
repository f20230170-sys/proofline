"""Dock 60. No decisions or target labels in the sample submission path."""

import csv

from generate import root

with (root / "guide.csv").open(encoding="utf-8", newline="") as stream:
    CASES = {r["file"]: r for r in csv.DictReader(stream)}


def catalogue():
    return list(CASES.values())


def render(name):
    if name not in CASES:
        raise KeyError(name)
    return (root / "lab" / name).read_bytes()
