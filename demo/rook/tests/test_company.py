"""Read-only integration checks over the retained, isolated Rook demo clone."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from demo.rook.company import Company


@pytest.fixture(scope="module")
def company():
    session = Path("artifacts/rook-guided-demo-20260915/session.json")
    if not session.exists():
        pytest.skip("Local Rook qualification clone is not installed")
    return Company(json.loads(session.read_text())["database"])


def test_current_projection_preserves_authorized_company_and_all_citations(company):
    view = company.snapshot()
    assert view["counts"] == {
        "objects": 51,
        "people": 27,
        "entries": 106,
        "sources": 235,
        "learned": 5,
    }
    assert "Diagnostic trace viewer" not in {o["name"] for o in view["objects"]}
    visible = {o["id"] for o in view["objects"]}
    for o in view["objects"]:
        for entry in o["entries"]:
            assert set(entry["sources"]) <= set(view["sources"])
            assert set(entry["related"]) <= visible
            assert entry["statement"]


@pytest.mark.parametrize(
    "day", ["2026-07-01", "2026-07-15", "2026-07-24", "2026-08-07", "2026-08-28"]
)
def test_date_projection_excludes_future_sources_and_state(company, day):
    view = company.snapshot(day)
    cutoff = datetime.fromisoformat(view["cutoff"])
    assert all(datetime.fromisoformat(s["recorded_at"]) <= cutoff for s in view["sources"].values())
    for o in view["objects"]:
        for entry in o["entries"]:
            assert datetime.fromisoformat(entry["recorded_at"]) <= cutoff
            assert set(entry["sources"]) <= set(view["sources"])
    assert (
        view["inquiries"] == []
    )  # Do not misrepresent current inquiry status as historical status.
    assert len(view["sources"]) < 235


def test_history_reconstructs_current_understanding_without_future_citations(company):
    latest = company.snapshot()
    for name in ["Anchor", "Harbor", "Rook Systems", "Priya Nair"]:
        o = next(o for o in latest["objects"] if o["name"] == name)
        state = {}
        for version in company.history(o["id"])["history"]:
            for change in version["changes"]:
                entry = change["after"] or change["before"]
                if change["after"] is None:
                    state.pop(entry["id"], None)
                else:
                    state[entry["id"]] = entry["statement"]
                for evidence_id in entry["sources"]:
                    assert datetime.fromisoformat(
                        latest["sources"][evidence_id]["recorded_at"]
                    ) <= datetime.fromisoformat(version["recorded_at"])
        assert state == {e["id"]: e["statement"] for e in o["entries"]}


def test_unknown_history_and_invalid_dates_are_rejected(company):
    with pytest.raises(KeyError):
        company.history("not-a-visible-object")
    with pytest.raises(ValueError):
        company.snapshot("2026-09-20")
