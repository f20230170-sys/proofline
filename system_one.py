"""Advisory order comparison. No model writes to the register or selects a PO."""

import atexit
import json
import math
import os
import select
import subprocess
import threading
import time
from pathlib import Path

import httpx

from decide_worker import REPOSITORY
from disclosure import advisory

LOCAL = REPOSITORY.split("/")[-1]
# Provisional routing cutoffs only, not calibrated probabilities of a valid invoice.
FLOOR = 0.85
MARGIN = 0.20


class LocalReader:
    """One warm, serial, isolated CPU worker per application process (macOS/Linux)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.child = None
        self.directory = None
        self.retry_at = 0

    def close(self):
        proc, self.child = self.child, None
        if proc is not None:
            proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()

    def predict(self, folder, text, products):
        if not self.lock.acquire(timeout=2):
            raise TimeoutError
        try:
            directory = Path(folder).expanduser().resolve(strict=True)
            if directory.name != "decide":
                raise ValueError("Use the isolated environment’s decide directory")
            if self.directory != directory:
                self.close()
                self.directory = directory
                self.retry_at = 0
            if time.monotonic() < self.retry_at:
                raise TimeoutError
            try:
                if self.child is None:
                    self.child = subprocess.Popen(
                        [
                            str(directory.parent / "bin/python"),
                            "-I",
                            str(Path(__file__).with_name("decide_worker.py")),
                            str(directory),
                        ],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        env={
                            "HF_HUB_OFFLINE": "1",
                            "HF_HUB_DISABLE_TELEMETRY": "1",
                            "TOKENIZERS_PARALLELISM": "false",
                            "OMP_NUM_THREADS": "2",
                            "PATH": os.defpath,
                        },
                    )
                child = self.child
                child.stdin.write(
                    json.dumps(dict(text=text, products=products)).encode() + b"\n"
                )
                child.stdin.flush()
                if not select.select([child.stdout], [], [], 30)[0]:
                    raise TimeoutError
                return json.loads(child.stdout.readline(512))
            except Exception:
                self.close()
                self.retry_at = time.monotonic() + 60
                raise
        finally:
            self.lock.release()


reader = LocalReader()
atexit.register(reader.close)


def probability(value):
    return type(value) in (float, int) and 0 <= value <= 1


def decide_local(folder, text, descriptions):
    labels = list(dict.fromkeys(s.strip().casefold() for s in descriptions))
    if len(labels) != len(descriptions) or "none of these products" in labels:
        # An indistinguishable description is not an order identifier.
        return "ambiguous", None, None
    if any(
        not s.strip() or len(s) > 160 or "[" in s or "]" in s for s in [text, *labels]
    ):
        return "unsupported", None, None
    answer = reader.predict(folder, text, descriptions)
    pos, score = answer["index"], answer["score"]
    if type(pos) is not int or not 0 <= pos <= len(labels) or not probability(score):
        raise ValueError
    if pos == len(labels):
        return "abstained", None, score
    if score < FLOOR:
        return "low_confidence", None, score
    return "suggested", str(pos), score


def jev(query, options):
    criteria = {str(i): p["description"] for i, p in enumerate(options)}
    criteria["none"] = "Ambiguous or no match"
    resp = httpx.post(
        "https://api.typesafe.ai/v1/systemone",
        headers={"Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"]},
        json={
            "model": "jev-latest",
            "state": query,
            "questions": {
                "match": {
                    "type": "choice",
                    "instructions": "Which exact product matches? Respect model numbers. Choose none if ambiguous.",
                    "criteria": criteria,
                }
            },
        },
        timeout=10,
    )
    if not resp.is_success:
        raise OSError
    answer = resp.json()["answers"]["match"]
    if answer["type"] != "choice" or answer["choice"] not in criteria:
        raise ValueError
    key, confidence, scores = (
        answer["choice"],
        answer["confidence"],
        answer["probabilities"],
    )
    if (
        not probability(confidence)
        or set(scores) != set(criteria)
        or not all(probability(s) for s in scores.values())
        or not math.isclose(sum(scores.values()), 1, abs_tol=0.01)
        or scores[key] != max(scores.values())
    ):
        raise ValueError
    if key == "none":
        return "abstained", None, confidence
    gap = scores[key] - max(s for k, s in scores.items() if k != key)
    if confidence < FLOOR or scores[key] < FLOOR or gap < MARGIN:
        return "low_confidence", None, confidence
    return "suggested", key, confidence


def attempt(calls, name, invoke):
    began = time.monotonic()
    try:
        status, choice, score = invoke()
    except Exception:
        # Neither prompts, HTTP response bodies, nor local exception text are evidence.
        status, choice, score = "unavailable", None, None
    calls.append(
        dict(
            model=name,
            task="po_comparison",
            status=status,
            ms=round(1000 * (time.monotonic() - began)),
            score=score,
            answers={"match": choice or "none"} if status != "unavailable" else {},
        )
    )
    return status


def compare(shortlist, data, rows, calls):
    """Retain original index order for local evidence and aliased fallback."""
    offered = shortlist(data, rows, calls)
    if not offered or len(data["items"]) != 1:
        return offered
    text = data["items"][0]["description"].strip()
    if not text or len(text) > 160:
        return offered
    products = [r["description"] for r in offered]
    directory = os.getenv("PROOFLINE_DECIDE_DIR")
    if directory:
        status = attempt(calls, LOCAL, lambda: decide_local(directory, text, products))
        if status not in {"unavailable", "low_confidence"}:
            return offered

    if os.getenv("TYPESAFE_API_KEY") and os.getenv("PROOFLINE_ENABLE_JEV") == "1":

        def fallback(query, options, trace):
            # Only this projection can cross the HTTP boundary. No second sort.
            state = query["items"][0]["description"]
            labels = [o["description"] for o in options]
            if state and all(labels):
                attempt(trace, "jev", lambda: jev(state, options))
            return options

        return advisory(fallback, data, offered, calls, presorted=True)
    return offered
