"""Read-only operator projections must agree with recorded evidence."""

from test_core import process

import app


def test_projection(store):
    approved = process(1)
    rejected = process(6)
    baseline = app.overview()
    result = app.overview(True)
    assert len(result.pop("controls")) == 30
    views = {job["id"]: job.pop("insights") for job in result["jobs"]}
    assert result["jobs"] == baseline["jobs"]
    direct = views[approved["id"]]
    assert direct["route"] == approved["ex"]["routing"]["outcome"]
    assert not direct["duplicate"] and not direct["reviewed"]
    assert direct["decision_ms"] == round(
        (approved["events"][-1]["time"] - approved["created"]) * 1000
    )
    assert views[rejected["id"]]["duplicate"]
    assert views[rejected["id"]]["controls"]["R08"] == "FAIL"
    assert app.detail(approved["id"])["status"] == "APPROVED"
