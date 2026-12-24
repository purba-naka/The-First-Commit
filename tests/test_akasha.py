import json
from pathlib import Path

import pytest

from first_commit.aether import LedgerError
from first_commit.agents import observe
from first_commit.akasha import RECALL_TOKENS, fidelity, recall, retell, run_skill, token_count
from first_commit.cli import main
from first_commit.models import FixtureResponse, Observation, Skill, StoryClaims
from first_commit.prompts import PROMPT_VERSION, build_messages
from first_commit.replay import replay
from first_commit.report import build_report
from first_commit.skills import (
    Saving,
    SavingsBook,
    SkillRejected,
    disable_skill,
    held_out_worlds,
    load_catalog_file,
    parse_proposal,
    published,
    render_stories,
    verify_skill,
)
from helpers import FakeClock, make_engine

SKILLS = Path(__file__).parents[1] / "scenarios" / "skills"
EVERYONE = [f"h{i:02d}" for i in range(1, 11)]
SUPPLY = {"food": 3, "water": 3}


def proposal(name="cadangan_air_v2"):
    return (SKILLS / f"{name}.json").read_text(encoding="utf-8")


@pytest.fixture
def skill():
    return parse_proposal(proposal())


def world(skill=None, users=EVERYONE, **options):
    options = {"scenario": "pasar_fajar_ketat", **options}
    return make_engine(skills=[skill] if skill else [], skill_users=users if skill else [], **options)


def of(engine, kind, **match):
    return [
        e for e in engine.store.events() if e.kind == kind and all(e.payload.get(k) == v for k, v in match.items())
    ]


def test_skill_replaces_repeated_decisions_at_no_energy_cost(skill):
    engine = world(skill, strategy="planned", fixture_policy="planner", energy_ae=1_000_000)
    engine.run_until()
    made = of(engine, "decision_made")
    assert {d.payload["rule_id"] for d in made} == {"skill:cadangan_air@2"}
    assert engine.ledger.statement()["attempts"] == []
    assert engine.state.score > 290
    replay(engine.store)


def test_t07_1_skill_stops_when_its_prerequisites_fail(skill):
    engine = world()
    obs = observe(engine.state, "h01")
    scenario = engine.manifest.scenario
    assert run_skill(skill, obs, scenario, SUPPLY).buy.qty_per_day == 3
    pricey = obs.model_copy(update={"last_price": {"food": 1, "water": 4}})
    assert run_skill(skill, pricey, scenario, SUPPLY) is None
    assert run_skill(skill, obs, scenario.model_copy(update={"storage_cap": 4}), SUPPLY) is None
    old = skill.prerequisites.model_copy(update={"rules_version": "pasar-0"})
    assert run_skill(skill.model_copy(update={"prerequisites": old}), obs, scenario, SUPPLY) is None
    with pytest.raises(SkillRejected, match="pasar-0"):
        parse_proposal(skill.model_copy(update={"prerequisites": old}).model_dump_json())


def test_new_decisions_still_reach_the_provider_when_the_skill_does_not_apply(skill):
    narrow = skill.model_copy(update={"prerequisites": skill.prerequisites.model_copy(update={"min_storage": 6})})
    engine = world(narrow, strategy="planned", fixture_policy="planner", energy_ae=1_000_000)
    engine.run_until(3)
    assert {d.payload["source"] for d in of(engine, "decision_made")} == {"fixture"}


def test_skill_hoards_in_good_times_and_shares_in_a_crisis(skill):
    obs = observe(world().state, "h01")
    scenario = world().manifest.scenario
    crisis = {"food": 3, "water": 1}
    assert run_skill(skill, obs, scenario, SUPPLY).buy.qty_per_day == 3
    assert run_skill(skill, obs, scenario, crisis).buy is None
    empty = obs.model_copy(update={"stock": {"food": 5, "water": 1}})
    assert run_skill(skill, empty, scenario, crisis).buy.qty_per_day == 1


def test_t07_1_private_memories_never_reach_someone_else():
    engine = world(memory=True, storytelling=True)
    engine.run_until()
    owners = {e.payload["memory_id"]: e.payload for e in of(engine, "memory_written")}
    used = 0
    for event in of(engine, "observation_frozen"):
        obs = Observation.model_validate(event.payload)
        assert sum(token_count(m.text) for m in obs.memories) <= RECALL_TOKENS
        for m in obs.memories:
            used += 1
            source = owners[m.memory_id]
            assert source["owner"] in (None, obs.agent_id)
            assert source["kind"] != "cerita"
            assert source["day"] <= obs.day and source["source_event_ids"]
        text = json.dumps(build_messages(obs, engine.manifest.scenario, "pasar-id-3"), ensure_ascii=False)
        for other in owners.values():
            if other["owner"] not in (None, obs.agent_id) and other["kind"] == "pengalaman":
                twin = any(m.text == other["text"] for m in obs.memories)
                assert twin or other["text"] not in text
    assert used > 0
    replay(engine.store)


def test_memory_prefers_relevant_and_ignores_outdated_notes():
    engine = world(memory=True)
    engine.run_until(20)
    state = engine.state
    obs = observe(state, "h01")
    found = recall(state, obs)
    assert found and any("air" in m.text for m in found)
    stale = state.model_copy(deep=True)
    for notes in [stale.facts, *stale.memories.values()]:
        for note in notes:
            note.rules_version = "pasar-0"
    assert recall(stale, obs) == []
    assert recall(state, obs.model_copy(update={"day": 99})) == []


def test_decisions_name_the_memories_they_could_use():
    engine = world(memory=True, strategy="planned", fixture_policy="planner", energy_ae=1_000_000)
    engine.run_until(20)
    with_memory = [e.payload for e in of(engine, "decision_made") if "memory_ids" in e.payload]
    written = {e.payload["memory_id"] for e in of(engine, "memory_written")}
    assert with_memory and all(set(p["memory_ids"]) <= written for p in with_memory)
    assert PROMPT_VERSION == "pasar-id-2"


def test_t07_2_savings_subtract_research_and_never_count_twice():
    book = SavingsBook(research_ae=1200)
    saving = Saving(skill="x@1", run_id="r1", comparator_ae=1500, actual_ae=500)
    book = book.record(saving).record(saving)
    assert book.net_ae == -200
    with pytest.raises(ValueError, match="angka lain"):
        book.record(saving.model_copy(update={"actual_ae": 0}))


def test_t07_3_license_outlives_the_author(skill):
    early = world(skill, users=["h01", "h02"], author_leaves_on=2)
    early.run_until()
    assert len(of(early, "skill_licensed")) == 2
    late = {e.payload["rule_id"] for e in of(early, "decision_made", actor_id="h01") if e.day > 20}
    assert late == {"skill:cadangan_air@2"}
    never = world(skill, author_leaves_on=1)
    never.run_until(3)
    assert of(never, "skill_licensed") == []


def test_license_expires_and_operator_can_disable_quickly(skill):
    short = world(skill.model_copy(update={"license_days": 5}), users=["h01"], author_leaves_on=2)
    short.run_until(8)
    used = {e.day for e in of(short, "decision_made", actor_id="h01") if "skill" in e.payload["rule_id"]}
    assert used == {1, 2, 3, 4, 5}
    stopped = world(skill, skill_shutdown={"cadangan_air@2": 4})
    stopped.run_until(6)
    used = {e.day for e in of(stopped, "decision_made") if "skill" in e.payload["rule_id"]}
    assert used == {1, 2, 3}
    replay(stopped.store)


def test_royalties_move_credits_without_creating_them(skill):
    engine = world(skill)
    engine.run_until(1)
    fees = [e.payload["fee"] for e in of(engine, "skill_licensed")]
    assert sorted(fees) == [0] + [2] * 9
    engine.run_until()
    assert sum(a.credits for a in engine.state.agents.values()) == 1000
    report = build_report(engine.manifest, engine.store.events())
    assert {a["agent_id"]: a["credits"] for a in report["agents"]} == {
        k: a.credits for k, a in engine.state.agents.items()
    }


@pytest.mark.parametrize("outcome", ["refused", "filtered", "unknown"])
def test_t07_4_blocked_text_reaches_no_memory_skill_or_prompt(outcome):
    secret = {"action": "set_plan", "rahasia_terlarang": "isi yang diblokir", "valid_days": 3}
    fixtures = [FixtureResponse(day=d, agent_id="h01", outcome=outcome, decision=secret) for d in (1, 11, 12)]
    engine = world(memory=True, storytelling=True, fixtures=fixtures, strategy="planned")
    engine.run_until()
    assert engine.state.closed
    everything = engine.state.model_dump_json() + "".join(e.model_dump_json() for e in engine.store.events())
    for event in of(engine, "observation_frozen", agent_id="h01"):
        obs = Observation.model_validate(event.payload)
        everything += json.dumps(build_messages(obs, engine.manifest.scenario, "pasar-id-3"))
    assert "rahasia" not in everything and "diblokir" not in everything
    with pytest.raises(SkillRejected, match="diblokir"):
        parse_proposal(proposal(), outcome)


@pytest.mark.parametrize(
    "change",
    [
        {"code": "import os; os.system('dir')"},
        {"rules": []},
        {"skill_id": "../../etc"},
        {"fee": -5},
        {"rules": [{"when": [], "buy": {"qty_per_day": 1, "price": 1, "url": "http://x"}, "valid_days": 1}]},
        {"rules": [{"when": [{"left": "stock.other", "op": "exec", "right": 1}], "valid_days": 1}]},
        {"rules": [{"when": [{"left": "__class__", "op": "<", "right": 1}], "valid_days": 1}]},
        {"rules": [{"when": [], "valid_days": 1}] * 7},
        {"rules": [{"when": [{"left": "credits", "op": "<", "right": 1}] * 4, "valid_days": 1}]},
    ],
)
def test_proposals_are_data_with_few_operators_never_code(change):
    with pytest.raises(SkillRejected):
        parse_proposal(json.dumps({**json.loads(proposal()), **change}))


def test_catalog_publishes_only_what_passes_unseen_worlds(tmp_path, skill):
    root, clock = tmp_path / "akasha", FakeClock()
    first = parse_proposal(proposal("cadangan_air"))
    assert not set(held_out_worlds(first)) & set(held_out_worlds(skill))
    assert all(name != skill.origin_scenario for name, _ in held_out_worlds(skill))
    entry, rows = verify_skill(root, first, clock)
    assert entry.status == "rejected" and any(r["worst_after"] < r["worst_before"] for r in rows)
    with pytest.raises(SkillRejected, match="rejected"):
        published(root, first.key)
    assert verify_skill(root, skill, clock)[0].status == "published"
    assert published(root, skill.key) == skill
    with pytest.raises(SkillRejected, match="naikkan versinya"):
        verify_skill(root, skill.model_copy(update={"fee": 9}), clock)
    disable_skill(root, skill.key, "uji")
    with pytest.raises(SkillRejected, match="disabled"):
        published(root, skill.key)
    with pytest.raises(SkillRejected, match="dinonaktifkan"):
        verify_skill(root, skill, clock)
    assert set(load_catalog_file(root / "catalog.json").entries) == {"cadangan_air@1", "cadangan_air@2"}


def test_energy_awards_are_transfers_not_new_money(skill):
    engine = world(energy_ae=100_000)
    ledger, w = engine.ledger, engine.manifest.world_id
    before = [ledger.available("agent", f"{w}/{a}") for a in EVERYONE]
    ledger.transfer(f"{w}/h01", f"{w}/h06", 4000, "hadiah cadangan_air@2")
    ledger.transfer(f"{w}/h01", f"{w}/h06", 4000, "hadiah cadangan_air@2")
    after = [ledger.available("agent", f"{w}/{a}") for a in EVERYONE]
    assert sum(before) == sum(after)
    assert (after[0], after[5]) == (6000, 14_000)
    with pytest.raises(LedgerError, match="tidak punya"):
        ledger.transfer(f"{w}/h01", f"{w}/h06", 6001, "terlalu besar")
    with pytest.raises(LedgerError, match="dunia yang sama"):
        ledger.transfer(f"{w}/h01", "dunia-lain/h06", 1, "lintas dunia")


def test_stories_drift_but_keep_their_origin():
    engine = world(storytelling=True)
    engine.run_until()
    chain = [e.payload for e in of(engine, "memory_written") if e.payload["kind"] == "cerita"]
    assert [m["generation"] for m in chain] == list(range(9))
    origin = {m["source_event_ids"][0] for m in chain}
    events = {e.event_id: e for e in engine.store.events()}
    assert len(origin) == 1 and events[origin.pop()].kind == "consumed"
    first = StoryClaims.model_validate(chain[0]["claims"])
    last = StoryClaims.model_validate(chain[-1]["claims"])
    assert fidelity(first, first) == (100, []) and fidelity(first, last)[0] < 100
    assert retell(first, 42, "s", 1) == retell(first, 42, "s", 1)
    assert engine.state.facts == []
    assert "Rekaman asli" in render_stories(engine.manifest, engine.store.events())
    replay(engine.store)


def test_cli_runs_a_published_skill(tmp_path, monkeypatch, capsys, skill):
    monkeypatch.chdir(tmp_path)
    assert main(["run", "--skill", "cadangan_air@2"]) == 1
    assert "tidak ada di katalog" in capsys.readouterr().err
    assert main(["skill", "verify", str(SKILLS / "cadangan_air_v2.json")]) == 0
    assert "published" in capsys.readouterr().out
    assert main(["run", "--scenario", "pasar_fajar_ketat", "--skill", "cadangan_air@2", "--stories"]) == 0
    assert main(["stories"]) == 0
    assert main(["replay"]) == 0
    assert main(["skill", "disable", "cadangan_air@2"]) == 0
    capsys.readouterr()
    assert main(["skill", "list"]) == 0
    assert "disabled" in capsys.readouterr().out
