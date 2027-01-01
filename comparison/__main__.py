"""Local comparison driver. Prints one portable aggregate JSON report on stdout."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .report import report
from .worker import ARMS, ROOT, SUITES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", choices=ARMS, nargs="+", default=["control"])
    parser.add_argument("--suite", choices=SUITES, default="marlin")
    args = parser.parse_args()
    if len(set(args.arms)) != len(args.arms):
        parser.error("Duplicate arm")
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "PATH",
            "LANG",
            "LC_ALL",
            "TESSDATA_PREFIX",
            "TMPDIR",
            "PROOFLINE_DECIDE_DIR",
            "PROOFLINE_BGE_DIR",
            "PROOFLINE_PROBE_PID",
        }
    }
    env["OMP_THREAD_LIMIT"] = "1"
    if set(args.arms) & {"mobile", "optimised"}:
        for k in ("PROOFLINE_DECIDE_DIR", "PROOFLINE_BGE_DIR"):
            if not env.get(k) or not Path(env[k]).is_dir():
                parser.error(f"Set {k} to a local checkpoint")
    if "mobile" in args.arms and not (ROOT.parent / ".venv-ocr/bin/python").is_file():
        parser.error("Missing .venv-ocr")
    if set(args.arms) - {"control"}:
        import httpx

        from local_readers import NUEXTRACT

        try:
            with httpx.Client(trust_env=False, timeout=4) as c:
                tags = (
                    c.get("http://127.0.0.1:11434/api/tags").raise_for_status().json()
                )
        except (httpx.HTTPError, ValueError):
            parser.error(
                "Local Ollama unavailable. Start the loopback server before benchmarking."
            )
        if not any(t["name"] == NUEXTRACT for t in tags["models"]):
            parser.error("Missing local NuExtract Q4_K_M")
    runs = []
    for arm in args.arms:
        job = subprocess.run(
            [sys.executable, "-m", "comparison.worker", arm, args.suite],
            cwd=ROOT.parent,
            env=env,
            stdout=subprocess.PIPE,
            check=True,
            timeout=3600,
        )
        runs.append(json.loads(job.stdout))
    data = report(runs, args.suite)
    print(json.dumps(data, indent=2, allow_nan=False))
    return int(any(r["issues"] or r["falseApprovals"] for r in data["runs"]))


if __name__ == "__main__":
    sys.exit(main())
