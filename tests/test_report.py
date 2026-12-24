import pytest

from first_commit.models import FixtureResponse
from first_commit.report import build_report, render_case, render_summary
from first_commit.scenario import load_fixtures
from helpers import make_engine


def finished(**options):
    engine = make_engine(**options)
    engine.run_until()
    return engine, build_report(engine.manifest, engine.store.events())


@pytest.mark.parametrize("name", ["pasar_fajar", "pasar_fajar_ketat"])
def test_ledger_reconciles_with_world_state(name):
    engine, report = finished(scenario=name)
    for row in report["ledger"]:
        flow = row["start"] + row["produced"] + row["bought"] - row["sold"] - row["consumed"] - row["discarded"]
        assert flow == row["end"] >= 0
        if row["day"] == 30:
            assert row["end"] == engine.state.agents[row["agent_id"]].stock[row["item"]]
    assert report["summary"]["score"] == engine.state.score
    assert {a["agent_id"]: a["credits"] for a in report["agents"]} == {
        k: a.credits for k, a in engine.state.agents.items()
    }


def test_every_shortage_links_to_order_plan_and_decision():
    engine, report = finished(scenario="pasar_fajar_ketat")
    events = {e.event_id: e for e in engine.store.events()}
    decisions = {e.payload["decision_id"] for e in events.values() if e.kind == "decision_made"}
    assert report["summary"]["shortage_count"] == 15
    for shortage in report["shortages"]:
        order = events[shortage["order_event_id"]].payload
        assert (order["agent_id"], order["item"]) == (shortage["agent_id"], shortage["item"])
        assert shortage["reason"] == order["reason"]
        assert shortage["decision_id"] in decisions
        assert "kekurangan" in render_case(
            engine.manifest, engine.store.events(), shortage["agent_id"], shortage["day"]
        )
    assert report["summary"]["recovered_on_day"] == 21


def test_blocked_share_separates_local_blocks_and_fallback():
    fixtures = [
        *load_fixtures("contoh_krisis"),
        FixtureResponse(day=1, agent_id="h05", outcome="local_block"),
        FixtureResponse(day=2, agent_id="h06", outcome="ok"),
    ]
    _, report = finished(fixtures=fixtures)
    summary = report["summary"]
    assert (summary["attempts_blocked"], summary["attempts_sent"], summary["local_blocks"]) == (2, 6, 1)
    assert summary["fallback_decisions"] == 1
    assert summary["continued_after_failure"] == 4
    assert summary["unused_fixtures"] == ["h06 hari 2"]
    assert "h06 hari 2" in render_summary(report)


def test_no_attempts_reports_not_applicable():
    _, report = finished()
    assert report["summary"]["blocked_share"] is None
    assert "N/A" in render_summary(report)
    assert report["summary"]["recovered_on_day"] is None
