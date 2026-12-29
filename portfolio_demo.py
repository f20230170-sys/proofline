"""Run the complete teaching portfolio before starting the local demo server."""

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

    app.init()
    names = app.overview()["samples"] + list(guided.CASES)
    assert [int(x.partition("-")[0]) for x in names] == list(range(1, 101))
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
    print("Synthetic portfolio", dict(outcomes))


if __name__ == "__main__":
    main()
