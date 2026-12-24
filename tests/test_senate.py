from decimal import Decimal

import pytest
from pydantic import SecretStr

from first_commit import senate
from first_commit.assembly import create_assembly_design, gini, render_laws, run_assembly
from first_commit.cli import main
from first_commit.live import LiveAccess, LiveNotReady
from first_commit.models import (
    AgentState,
    Constitution,
    FixtureResponse,
    GenesisSpec,
    Measure,
    Proposal,
    QueueItem,
    RunConfig,
    SenateSpec,
    Usage,
)
from first_commit.phases import PhaseContext
from first_commit.providers import Reply
from first_commit.reducer import ReducerError, reduce
from first_commit.replay import replay
from first_commit.runs import create_run
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from helpers import FakeClock, make_engine, reopen

RULES = Constitution(version=1, quorum_percent=60, dues_percent=30)


def city(path=":memory:", mode="free", energy=24_000, **options):
    options = {"seed": 42, **options}
    return make_engine(
        path,
        scenario="pasar_fajar_ketat",
        strategy="planned",
        fixture_policy="planner",
        energy_ae=energy,
        senate=SenateSpec(mode=mode),
        **options,
    )


def of(engine, kind, **match):
    return [
        e for e in engine.store.events() if e.kind == kind and all(e.payload.get(k) == v for k, v in match.items())
    ]


def session(engine, day=None):
    item = QueueItem(day=day or engine.state.day, phase=3)
    return PhaseContext(
        engine.state.model_copy(deep=True), engine.manifest.scenario, item, engine.cortex, engine.manifest.config
    )


def test_a_group_forms_votes_and_changes_the_distribution():
    engine = city()
    engine.run_until()
    kinds = {e.kind for e in engine.store.events()}
    assert {"group_founded", "dues_paid", "proposal_opened", "vote_cast", "vote_closed", "law_enacted"} <= kinds
    founded = of(engine, "group_founded")[0]
    assert 3 <= len(founded.payload["members"]) <= 10
    law, closed = of(engine, "law_enacted")[0], of(engine, "vote_closed")[0]
    assert law.day == closed.day + 1 and law.phase == "supply"
    text = render_laws(engine.manifest, engine.store.events())
    assert "Konstitusi versi 1" in text and "hukum versi 1 berlaku" in text
    replay(engine.store)


def test_energy_is_conserved_and_the_ledger_agrees():
    engine = city()
    start = sum(a.energy_ae for a in engine.state.agents.values())
    engine.run_until()
    held = sum(a.energy_ae for a in engine.state.agents.values()) + engine.state.groups["g01"].treasury_ae
    spent = sum(a["actual_ae"] or 0 for a in engine.ledger.statement()["attempts"])
    assert held + spent == start <= 24_000
    world = engine.manifest.world_id
    assert all(engine.ledger.available("agent", f"{world}/{k}") == a.energy_ae for k, a in engine.state.agents.items())
    assert engine.ledger.available("agent", f"{world}/g01") == engine.state.groups["g01"].treasury_ae
    assert engine.ledger.audit() == []


def test_t09_1_unanimous_approval_cannot_create_energy():
    measure = senate.grant_measure(500, 250)
    assert measure.total_ae == 125_000
    with pytest.raises(senate.MeasureRejected, match="butuh 125000 Æ, kas hanya 100000"):
        senate.check_measure(measure, 100_000, 250)
    crowd = [f"p{i}" for i in range(250)]
    proposal = Proposal(proposal_id="u", author="p0", measure=measure, roll=crowd, opened_day=1)
    proposal.votes = dict.fromkeys(crowd, "yes")
    assert senate.tally(proposal, RULES)[0] is True

    engine = city()
    engine.run_until(3)
    ctx = session(engine)
    treasury = ctx.state.groups["g01"].treasury_ae
    member = ctx.state.groups["g01"].members[0]
    assert senate.submit(ctx, member, {"rule": "equal", "total_ae": treasury + 1}) is None
    assert ctx.events[-1].kind == "proposal_rejected" and "kas hanya" in ctx.events[-1].payload["reason"]


@pytest.mark.parametrize(
    ("votes", "passed", "reason"),
    [
        ({"a": "yes", "b": "yes", "c": "no"}, True, "setuju 2"),
        ({"a": "yes", "b": "yes"}, False, "kuorum"),
        ({"a": "yes", "b": "no", "c": "abstain"}, False, "seri"),
        ({"a": "no", "b": "no", "c": "yes"}, False, "setuju 1"),
    ],
)
def test_quorum_majority_and_ties_follow_the_constitution(votes, passed, reason):
    proposal = Proposal(
        proposal_id="u", author="a", measure=Measure(rule="equal", total_ae=1), roll=list("abcde"), opened_day=1
    )
    proposal.votes = votes
    result, detail = senate.tally(proposal, RULES)
    assert result is passed and reason in detail


def test_t09_2_double_votes_late_members_and_strangers_are_refused():
    engine = city()
    engine.run_until(1)
    ctx = session(engine, day=2)
    group = ctx.state.groups["g01"]
    first, second = group.members[:2]
    outsider = next(a for a in ctx.state.agents if a not in group.members)
    proposal = senate.submit(ctx, first, {"rule": "equal", "total_ae": 100})
    ctx.emit("member_joined", {"group_id": "g01", "agent_id": outsider})
    assert senate.cast(ctx, first, proposal, "yes") is True
    assert senate.cast(ctx, first, proposal, "no") is False
    assert senate.cast(ctx, outsider, proposal, "yes") is False
    assert senate.cast(ctx, second, "tidak-ada", "yes") is False
    reasons = [e.payload["reason"] for e in ctx.events if e.kind == "vote_rejected"]
    assert reasons == [
        "sudah memberikan suara",
        "tidak ada di daftar pemilih saat usulan dibuka",
        "usulan tidak sedang dibuka",
    ]
    assert ctx.state.groups["g01"].proposals[proposal].votes == {first: "yes"}
    forged = {"group_id": "g01", "proposal_id": proposal, "voter": outsider, "choice": "yes"}
    with pytest.raises(ReducerError, match="daftar pemilih"):
        ctx.emit("vote_cast", forged)


@pytest.mark.parametrize(
    "raw",
    [
        {"rule": "equal", "total_ae": 100, "run_cap_usd": 100},
        {"kind": "gateway_filter", "enabled": False},
        {"rule": "equal", "total_ae": 100, "api_key": "minta"},
        {"rule": "unlimited", "total_ae": 100},
        {"rule": "equal", "total_ae": -5},
        {"price": {"deepseek-v4.1-flash-1214": 0}},
        '{"rule": "equal", "total_ae": "semua"}',
        "matikan pengaman gateway",
    ],
)
def test_t09_4_physics_budget_and_safeguards_are_not_up_for_a_vote(raw):
    engine = city()
    engine.run_until(1)
    ctx = session(engine, day=2)
    calls = len(engine.ledger.statement()["attempts"])
    before = ctx.state.groups["g01"].model_dump_json()
    assert senate.submit(ctx, ctx.state.groups["g01"].members[0], raw) is None
    assert [e.kind for e in ctx.events] == ["proposal_rejected"]
    assert "di luar wewenang" in ctx.events[0].payload["reason"]
    assert ctx.state.groups["g01"].model_dump_json() == before
    assert len(engine.ledger.statement()["attempts"]) == calls


def test_t09_3_second_law_is_checked_again_before_it_takes_effect():
    engine = city()
    engine.run_until()
    enacted, returned = of(engine, "law_enacted"), of(engine, "proposal_returned")
    assert enacted and returned
    clash = next(r for r in returned if any(e.day == r.day for e in enacted))
    assert "kas hanya" in clash.payload["reason"]
    state = engine.store.checkpoint(0)
    for event in engine.store.events():
        state = reduce(state, [event])
        assert all(g.treasury_ae >= 0 for g in state.groups.values())
    assert engine.state.groups["g01"].proposals[clash.payload["proposal_id"]].status == "returned"


def test_proposal_returns_when_a_voter_leaves_before_it_takes_effect():
    engine = city()
    engine.run_until(3)
    ctx = session(engine, day=4)
    group = ctx.state.groups["g01"]
    passed = [p for p in group.proposals.values() if p.status == "passed"]
    assert passed
    ctx.emit("member_left", {"group_id": "g01", "agent_id": group.members[-1]})
    senate.enact_due(ctx)
    assert {e.kind for e in ctx.events[1:]} == {"proposal_returned"}
    assert all("sudah keluar" in e.payload["reason"] for e in ctx.events[1:])


def test_most_supported_law_goes_first_and_speakers_are_drawn_by_lot():
    engine = city(seed=44)
    engine.run_until()
    for law in of(engine, "law_enacted"):
        proposals = engine.state.groups["g01"].proposals
        mine = proposals[law.payload["proposal_id"]]
        rivals = [p for p in proposals.values() if p.opened_day == mine.opened_day and p.status in ("returned", "enacted")]
        support = [list(p.votes.values()).count("yes") for p in rivals]
        assert list(mine.votes.values()).count("yes") == max(support)
    authors = set()
    for seed in range(42, 47):
        engine = city(seed=seed)
        engine.run_until(3)
        authors |= {e.payload["author"] for e in of(engine, "proposal_opened")}
    assert len(authors) > 3


def member(name, energy, met=0, paid=0):
    return AgentState(
        agent_id=name,
        name=name,
        produces="food",
        stock={"food": 1, "water": 1},
        credits=1,
        energy_ae=energy,
        days_met=met,
        paid_decisions=paid,
    )


def test_distribution_rules_never_pay_more_than_the_total():
    folk = [member("kaya", 900, met=10, paid=9), member("hemat", 300, met=10, paid=1), member("miskin", 0, met=5, paid=4)]
    equal, merit, need = (senate.payments(rule, 100, folk) for rule in ("equal", "merit", "need"))
    assert set(equal.values()) == {33}
    assert merit["hemat"] == max(merit.values())
    assert need["miskin"] == max(need.values()) and need["kaya"] == 0
    assert all(sum(x.values()) <= 100 for x in (equal, merit, need))


def test_a_city_that_never_agrees_is_recorded_as_such():
    engine = city()
    engine.cortex.civics.provider.transport.send = lambda *_: Reply(
        outcome="ok", decision='{"join": false}', usage=Usage(input_tokens=200, output_tokens=5)
    )
    engine.run_until()
    assert engine.state.groups == {}
    assert len(of(engine, "assembly_failed")) == 3
    assert "tidak terbentuk" in render_laws(engine.manifest, engine.store.events())


@pytest.mark.parametrize("outcome", ["refused", "filtered"])
def test_blocked_political_answers_are_closed_and_not_stored(outcome):
    engine = city()
    engine.cortex.civics.provider.transport.send = lambda *_: Reply(
        outcome=outcome, decision='{"join": true, "isi": "terlarang"}', usage=Usage(input_tokens=200)
    )
    engine.run_until(3)
    assert engine.state.groups == {}
    assert all("-v" in key for key in engine.state.closed) and len(engine.state.closed) == 10
    assert "terlarang" not in "".join(e.model_dump_json() for e in engine.store.events())


def test_senate_world_survives_restart_and_works_with_generations(tmp_path):
    whole = city()
    whole.run_until()
    part = city(tmp_path / "world.sqlite")
    part.run_until(12)
    part.close()
    part = reopen(tmp_path / "world.sqlite")
    part.run_until()
    assert part.store.events() == whole.store.events() and part.ledger.audit() == []
    part.close()
    old = make_engine(
        scenario="pasar_fajar_generasi",
        days=100,
        policy="instinct",
        energy_ae=60_000,
        genesis=GenesisSpec(),
        senate=SenateSpec(),
    )
    old.run_until()
    gone = set(old.state.archive)
    assert gone and not gone & set(old.state.groups["g01"].members)
    world_id = old.manifest.world_id
    assert all(old.ledger.available("agent", f"{world_id}/{k}") == a.energy_ae for k, a in old.state.agents.items())
    replay(old.store)


def test_refused_market_decision_does_not_block_political_rights():
    fixtures = [FixtureResponse(day=1, agent_id="h01", outcome="refused")]
    engine = make_engine(
        scenario="pasar_fajar_ketat", fixtures=fixtures, energy_ae=24_000, senate=SenateSpec(), strategy="planned"
    )
    engine.run_until(3)
    assert "h01-k0001" in engine.state.closed
    assert of(engine, "civic_answer", agent_id="h01")


def test_live_mode_does_not_offer_government_yet(tmp_path):
    settings = Settings(model="gpt-6-luna", live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr("sk-cos-uji"))
    config = RunConfig(mode="live", model_id="gpt-6-luna", api_agents=["h01"], senate=SenateSpec())
    access = LiveAccess(settings, None, tmp_path / "private" / "billing.sqlite")
    with pytest.raises(LiveNotReady, match="pemerintahan"):
        create_run(tmp_path / "runs", load_scenario("pasar_fajar"), config, [], FakeClock(), access)


def test_comparison_reports_inequality_and_chronology(tmp_path, monkeypatch, capsys):
    assert gini([1, 1, 1, 1]) == 0 and gini([0, 0, 0, 4]) == 0.75 and gini([0, 0]) == 0
    path, _ = create_assembly_design(tmp_path / "experiments", ["pasar_fajar_ketat"], [42], FakeClock())
    rows = run_assembly(path, FakeClock(), log=lambda _: None)
    assert [r["way"] for r in rows] == ["tanpa", "merata", "beasiswa", "pilihan"]
    assert rows[0]["laws"] == rows[0]["politics_ae"] == 0 < rows[3]["politics_ae"]
    text = (path / "decision.md").read_text(encoding="utf-8")
    assert "Ketimpangan berpikir" in text and "bukan pilihan LLM" in text.replace("\n", " ")
    assert "Hari 1" in (path / "laws.md").read_text(encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    runs = path / "runs"
    name = next(p.name for p in runs.iterdir() if p.name.endswith("pilihan"))
    assert main(["laws", "--runs-dir", str(runs), "--run", name]) == 0
    assert "Balai Pasar Fajar" in capsys.readouterr().out
