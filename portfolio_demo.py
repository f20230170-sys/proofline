"""Run the complete teaching portfolio before starting the local demo server."""

import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def main():
    url = os.environ.get("DATABASE_URL", "")
    if (
        not url.startswith("sqlite:///.demo/session.")
        or Path(url.removeprefix("sqlite:///")).exists()
    ):
        raise SystemExit(
            "Use PROOFLINE_PORTFOLIO=1 bash run.sh --demo with a fresh demo database."
        )
    import app
    import guided
    from comparison.portfolio import coverage

    app.init()
    names = sorted(app.overview()["samples"]) + [x["file"] for x in guided.catalogue()]
    assert [int(x.partition("-")[0]) for x in names] == list(range(1, 61))
    outcomes = Counter()
    for i, name in enumerate(names, 1):
        if i == 16:
            continue
        group = [name, names[15]] if i == 15 else [name]
        ids = [app.sample(f)["id"] for f in group]
        claims = [app.claim() for _ in group]
        if len(group) > 1:
            with ThreadPoolExecutor(2) as workers:
                list(workers.map(app.process, claims))
        else:
            app.process(claims[0])
        for file, job in zip(group, ids, strict=True):
            status = app.detail(job)["status"]
            outcomes[status] += 1
            print(file, status, flush=True)
    report = coverage(app.overview(True)["jobs"])
    if report["invoices"] != len(names) or report["decisions"] != dict(outcomes):
        raise RuntimeError("Portfolio summary does not match processed invoices")
    print("Synthetic portfolio", dict(outcomes))
    print("Route coverage", json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
