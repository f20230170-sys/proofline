"""The release gate never writes a reference, alters a branch or authorises an invoice."""

import json
import os
import subprocess
import sys

from .corpus import ROOT, corpus
from .score import compare

CANDIDATES = ("local", "drop-total")


def assess(candidate="local"):
    if candidate not in CANDIDATES:
        raise ValueError("Unknown offline candidate")
    # Do not inherit provider keys, tracing, active workspaces, hooks or production URLs.
    result = subprocess.run(
        [sys.executable, "-m", "evaluation.worker", candidate],
        cwd=ROOT.parent,
        env={
            k: os.environ[k]
            for k in (
                "PATH",
                "SYSTEMROOT",
                "LANG",
                "LC_ALL",
                "TMPDIR",
                "TESSDATA_PREFIX",
            )
            if k in os.environ
        },
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    measured = json.loads(result.stdout)
    if measured["candidate"] != candidate:
        raise ValueError("Mismatched reader")
    return compare(
        measured, json.loads((ROOT / "reference.json").read_text()), corpus()
    )
