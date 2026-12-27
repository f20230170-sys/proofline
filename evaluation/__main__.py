"""Run from the repository root: python -m evaluation [--candidate drop-total]."""

import argparse
import json
import subprocess
import sys

from . import CANDIDATES, assess


def main():
    parser = argparse.ArgumentParser(description="Offline Proofline release gate")
    parser.add_argument("--candidate", choices=CANDIDATES, default="local")
    args = parser.parse_args()
    try:
        report = assess(args.candidate)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        print(
            f"Evaluation invalid ({type(exc).__name__}); promotion blocked. Check suite, reference and runtime.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["promotable"] else 1


if __name__ == "__main__":
    sys.exit(main())
