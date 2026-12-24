import json
import shutil
import subprocess
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit import chronicle as chronicle_module
from first_commit.aether import Ledger
from first_commit.chronicle import (
    ArchiveConflict,
    ArchiveMismatch,
    check_link,
    open_chronicle,
    read_archive,
    write_chronicle,
)
from first_commit.cli import main
from first_commit.fork import ForkRejected, create_fork, origin_from_archive, origin_from_run
from first_commit.live import LiveAccess
from first_commit.migrate import SchemaMismatch, current_manifest, migrate
from first_commit.models import (
    CLOSED_IN_PARENT,
    SCHEMA_VERSION,
    ConsultantSpec,
    FixtureResponse,
    GenesisSpec,
    RunConfig,
    SenateSpec,
)
from first_commit.reducer import _HANDLERS, EventGap, ReducerError, reduce
from first_commit.replay import replay
from first_commit.report import build_report
from first_commit.runs import create_run, fork_opening, open_store, reopen
from first_commit.sanitize import SANITIZERS, SecretFound, refuse_secrets, sanitize_event, sanitize_state
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from first_commit.skills import SkillRejected, load_catalog_file, parse_proposal
from first_commit.store import EventConflict
from first_commit.story import Claim, ClaimRejected, check_claims, narrate
from first_commit.timelines import (
    NotRelated,
    compare_worlds,
    create_timeline_design,
    first_difference,
    render_comparison,
    run_timelines,
)
from helpers import FakeClock

SENATE = {"strategy": "planned", "fixture_policy": "planner", "energy_ae": 15_000, "senate": SenateSpec()}
PLANNER = {"strategy": "planned", "fixture_policy": "planner", "energy_ae": 9_000}


def start(runs, scenario="pasar_fajar_ketat", clock=None, fixtures=(), until=None, name=None, **config):
    clock = clock or FakeClock()
    path, engine = create_run(
        runs, load_scenario(scenario), RunConfig(**config), list(fixtures), clock, run_id=name or "induk"
    )
    engine.run_until(until)
    engine.close()
    return path


def branch(runs, parent, day, changes=None, name="cabang", access=None, clock=None, run=True):
    path, engine = create_fork(
        runs, origin_from_run(parent, day, clock or FakeClock()), changes or {}, clock or FakeClock(), access, name
    )
    if run:
        engine.run_until()
    engine.close()
    return path


def events_of(path):
    store = open_store(path, FakeClock())
    try:
        return store.events()
    finally:
        store.close()


def manifest_of(path):
    store = open_store(path, FakeClock())
    try:
        return store.manifest()
    finally:
        store.close()


@pytest.fixture(scope="module")
def city(tmp_path_factory):
    runs = tmp_path_factory.mktemp("kota")
    return start(runs, **SENATE)


@pytest.fixture
def live(tmp_path):
    server = FakeCosmosin()

    class Live:
        ledger_path = tmp_path / "private" / "billing.sqlite"
        runs = tmp_path / "runs"
        clock = FakeClock()
        posts = server.posts
        replies = server.replies

        def access(self):
            settings = Settings(model=MODEL, live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr(KEY))
            return LiveAccess(settings, server.client(), self.ledger_path)

        def start(self, until=None):
            config = RunConfig(mode="live", model_id=MODEL, api_agents=["h01"])
            scenario = load_scenario("pasar_fajar_ketat")
            path, engine = create_run(self.runs, scenario, config, [], self.clock, self.access(), "asli")
            engine.run_until(until)
            engine.close()
            return path

        def statement(self):
            ledger = Ledger(self.ledger_path, "live", self.clock)
            try:
                return ledger.statement()
            finally:
                ledger.close()

    yield Live()
    server.close()


WORLDS = {
    "aturan": {},
    "hemat energi": PLANNER,
    "senat": SENATE,
    "jasa": {
        "strategy": "planned",
        "hiring": "trust",
        "consultants": {"h06": ConsultantSpec(ask=3, policy="planner")},
        "energy_ae": 60_000,
    },
    "ingatan": {**PLANNER, "memory": True, "storytelling": True},
    "generasi": {
        "scenario": "pasar_fajar_generasi",
        "policy": "instinct",
        "days": 60,
        "energy_ae": 400_000,
        "genesis": GenesisSpec(),
        "portraits": True,
    },
}


@pytest.mark.parametrize("kind", WORLDS)
def test_t10_3_unchanged_branch_repeats_its_parent_exactly(tmp_path, kind):
    parent = start(tmp_path, **WORLDS[kind])
    before = events_of(parent)
    path = branch(tmp_path, parent, 12)
    found = compare_worlds(parent, path, FakeClock())
    assert found["identical"], found["first_difference"]
    assert found["rules"] == {}
    assert events_of(parent) == before
    manifest = manifest_of(path)
    assert manifest.world_id != manifest_of(parent).world_id
    assert manifest.parent_id == manifest_of(parent).world_id
    assert manifest.fork.fork_event_id == next(e.event_id for e in before if e.seq == manifest.fork.fork_seq)


def test_t10_3_one_changed_rule_changes_only_its_own_branch(tmp_path, city):
    before = events_of(city)
    same = branch(tmp_path, city, 12, name="a")
    loose = branch(tmp_path, city, 12, {"senate.quorum_percent": 30}, name="b")
    assert events_of(city) == before
    assert compare_worlds(city, same, FakeClock())["identical"]
    found = compare_worlds(same, loose, FakeClock())
    assert found["rules"] == {"senate.quorum_percent": [60, 30]}
    assert not found["identical"]
    left, right = found["measures"]
    assert right["laws"] > left["laws"] and right["lost_to_quorum"] < left["lost_to_quorum"]
    assert all(e.day > 12 for e in found["first_difference"])
    text = render_comparison(found)
    assert "| `senate.quorum_percent` | 60 | 30 |" in text and found["a"].world_id in text
    store = open_store(loose, FakeClock())
    group = store.checkpoint().groups["g01"]
    assert (group.constitution.version, group.constitution.quorum_percent) == (2, 30)
    store.close()


def test_branch_survives_restart_replays_and_reports_from_its_own_start(tmp_path, city):
    whole = branch(tmp_path, city, 12, name="utuh")
    path = branch(tmp_path, city, 12, name="putus", run=False)
    engine = reopen(path, FakeClock())
    engine.run_until(15)
    engine.close()
    engine = reopen(path, FakeClock())
    engine.run_until()
    opening, events = fork_opening(engine.store), engine.store.events()
    result = replay(engine.store)
    assert (result.from_day, result.to_day) == (12, 30)
    report = build_report(engine.manifest, events, opening)
    assert [d["day"] for d in report["daily"]] == list(range(13, 31))
    assert {a["agent_id"]: a["credits"] for a in report["agents"]} == {
        a.agent_id: a.credits for a in engine.state.agents.values()
    }
    ends = {(r["agent_id"], r["item"]): r["end"] for r in report["ledger"] if r["day"] == 30}
    assert ends == {(a.agent_id, i): q for a in engine.state.agents.values() for i, q in a.stock.items()}
    engine.close()
    assert first_difference(events, events_of(whole)) is None


def test_branch_of_a_branch_and_longer_horizon(tmp_path, city):
    first = branch(tmp_path, city, 12, name="satu")
    second = branch(tmp_path, first, 20, name="dua")
    assert compare_worlds(first, second, FakeClock())["identical"]
    longer = branch(tmp_path, city, 30, {"days": 35}, name="lanjut")
    assert max(e.day for e in events_of(longer)) == 35
    with pytest.raises(NotRelated):
        compare_worlds(second, city, FakeClock())
    with pytest.raises(ForkRejected, match="tidak ada hari tersisa"):
        branch(tmp_path, city, 30, name="habis")


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"energy_ae": 1_000_000}, "energy_ae tidak bisa diubah"),
        ({"seed": 7}, "seed tidak bisa diubah"),
        ({"mode": "live"}, "mode tidak bisa diubah"),
        ({"senate.quorum_percent": 0}, "tidak sah"),
        ({"senate.mode": "raja"}, "tidak sah"),
    ],
)
def test_branch_cannot_change_budget_physics_or_live_rights(tmp_path, city, changes, reason):
    with pytest.raises(ForkRejected, match=reason):
        branch(tmp_path, city, 12, changes)
    assert not (tmp_path / "cabang").exists()


def test_branch_copies_no_energy_beyond_what_was_left(tmp_path):
    parent = start(tmp_path, **PLANNER)
    spent = sum(e.payload["cost_ae"] or 0 for e in events_of(parent) if e.kind == "attempt_recorded" and e.day <= 12)
    fork = manifest_of(branch(tmp_path, parent, 12)).fork
    shares = 9_000 // 10 * 10
    assert spent > 0 and sum(fork.opening_energy.values()) == shares - spent


def test_t10_1_branch_or_restore_never_touches_the_real_bill(tmp_path, live):
    parent = live.start()
    before, sent = live.statement(), len(live.posts)
    assert before["cycles"][0]["final_ae"] > 0 and sent > 0

    path = branch(live.runs, parent, 0, clock=live.clock)
    manifest = manifest_of(path)
    assert manifest.config.mode == "fixture" and not manifest.config.api_agents
    assert manifest.fork.changes["mode"] == ["live", "fixture"]
    assert not any(manifest.fork.opening_energy.values())

    root = tmp_path / "sejarah"
    head = write_chronicle(parent, root, live.clock, lambda line: None)
    archive = read_archive(root, head.world_id)
    restored, engine = create_fork(live.runs, origin_from_archive(archive, 0), {}, live.clock)
    engine.run_until()
    engine.close()
    assert live.statement() == before and len(live.posts) == sent
    with pytest.raises(ForkRejected, match="cabang live hanya"):
        create_fork(live.runs, origin_from_archive(archive, 0), {}, live.clock, live.access())
    with pytest.raises(ForkRejected, match="cabang live hanya"):
        branch(live.runs, restored, 5, name="palsu", access=live.access(), clock=live.clock)


def test_live_branch_gets_a_new_allocation_and_copies_no_reservation(live):
    parent = live.start(until=8)
    before = live.statement()
    path = branch(live.runs, parent, 1, access=live.access(), clock=live.clock)
    after, world = live.statement(), manifest_of(path).world_id
    assert after["attempts"][: len(before["attempts"])] == before["attempts"]
    fresh = after["attempts"][len(before["attempts"]) :]
    assert fresh and {a["world_id"] for a in fresh} == {world}
    assert not {a["decision_id"] for a in fresh} & {"h01-k0001"}


def test_t10_4_branch_never_resends_what_its_parent_had_closed(live):
    live.replies += [completion(), completion(refusal="tidak bisa")]
    parent = live.start()
    refused = next(e for e in events_of(parent) if e.payload.get("outcome") == "refused")
    decision_id = refused.payload["decision_id"]
    sent = len(live.posts)
    path = branch(live.runs, parent, refused.day - 1, access=live.access(), clock=live.clock)
    asked = [a["decision_id"] for a in live.statement()["attempts"]]
    assert asked.count(decision_id) == 1 and len(live.posts) > sent
    made = next(e for e in events_of(path) if e.payload.get("decision_id") == decision_id)
    assert (made.payload["outcome"], made.payload["reason"], made.payload["cost_ae"]) == ("refused", CLOSED_IN_PARENT, 0)
    store = open_store(path, live.clock)
    replay(store)
    assert store.checkpoint().closed[decision_id] == "refused"
    store.close()


REFUSED = FixtureResponse(day=15, agent_id="h01", outcome="refused", decision={"rahasia": "potongan"})


def test_t10_4_refusal_after_the_branch_point_still_closes_the_branch(tmp_path):
    asked = {"fixtures": [REFUSED], "policy": "hoarder", "clock": FakeClock()}
    parent = start(tmp_path, until=12, **asked)
    path = branch(tmp_path, parent, 10, run=False)
    engine = reopen(parent, FakeClock())
    engine.run_until()
    engine.close()

    engine = reopen(path, FakeClock())
    engine.cortex.provider.decide = lambda *_: pytest.fail("permintaan tertutup dikirim ulang")
    engine.run_until()
    assert engine.state.closed == {"h01-k0015": "refused"}
    assert build_report(engine.manifest, engine.store.events(), fork_opening(engine.store))["summary"]["attempts_sent"] == 0
    assert "potongan" not in engine.manifest.model_dump_json()
    engine.close()

    root = tmp_path / "sejarah"
    head = write_chronicle(parent, root, FakeClock(), lambda line: None)
    assert head.closed == {"h01-k0015": "refused"}
    assert not any("potongan" in p.read_text(encoding="utf-8") for p in (root / head.world_id).rglob("*.*") if p.is_file())
    _, engine = create_fork(tmp_path, origin_from_archive(read_archive(root, head.world_id), 10), {}, FakeClock())
    engine.cortex.provider.decide = lambda *_: pytest.fail("permintaan tertutup dikirim ulang")
    engine.run_until()
    assert engine.state.closed == {"h01-k0015": "refused"}
    engine.close()


def write(path, root):
    return write_chronicle(path, root, FakeClock(), lambda line: None)


def test_chronicle_commits_eras_not_ticks_and_links_two_histories(tmp_path, city):
    root = tmp_path / "sejarah"
    loose = branch(tmp_path, city, 12, {"senate.quorum_percent": 30})
    heads = [write(city, root), write(loose, root)]
    log = subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, encoding="utf-8").stdout
    titles = log.splitlines()
    assert len(titles) == 1 + sum(len(h.eras) for h in heads) < 25
    assert any("hukum versi 1 berlaku" in t for t in titles) and any("produksi air" in t for t in titles)
    assert not subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True).stdout

    child = read_archive(root, heads[1].world_id)
    assert check_link(root, child) == f"tertaut ke {heads[0].world_id} pada {heads[1].fork_event_id}"
    assert write(city, root) == heads[0]
    assert (root / heads[1].world_id / "laws.md").is_file()
    shutil.rmtree(root / heads[0].world_id)
    assert "tidak ada di arsip ini" in check_link(root, child)


def test_chronicle_continues_where_it_stopped(tmp_path):
    parent = start(tmp_path, until=7, **SENATE)
    root = tmp_path / "sejarah"
    assert write(parent, root).eras[-1].day == 7
    engine = reopen(parent, FakeClock())
    engine.run_until()
    engine.close()
    head = write(parent, root)
    assert head.eras[-1].day == 30
    assert len(read_archive(root, head.world_id).events) == len(events_of(parent))


def test_t10_2_restore_from_a_clean_copy_continues_identically(tmp_path, city):
    root, copy = tmp_path / "sejarah", tmp_path / "salinan"
    head = write(city, root)
    subprocess.run(["git", "clone", "-q", str(root), str(copy)], check=True, capture_output=True)
    archive = read_archive(copy, head.world_id)
    path, engine = create_fork(tmp_path / "pulih", origin_from_archive(archive, 17), {}, FakeClock())
    engine.run_until()
    engine.close()
    original = [e for e in events_of(city) if e.day > 17]
    assert manifest_of(path).fork.kind == "restore"
    assert first_difference(original, events_of(path)) is None
    with pytest.raises(LookupError, match="mencakup hari 0 sampai 30"):
        archive.at(31)


def test_t10_2_missing_event_is_named_and_never_filled(tmp_path, city):
    root = tmp_path / "sejarah"
    head = write(city, root)
    page = root / head.world_id / "events" / f"d{head.eras[1].day:04d}.jsonl"
    lines = page.read_text(encoding="utf-8").splitlines(keepends=True)
    for index in (0, 5, len(lines) - 1):
        lost = json.loads(lines[index])["event_id"]
        page.write_text("".join(lines[:index] + lines[index + 1 :]), encoding="utf-8", newline="\n")
        with pytest.raises(EventGap, match=lost):
            read_archive(root, head.world_id)


def test_archive_with_other_checksum_or_schema_is_marked_incompatible(tmp_path, city):
    root = tmp_path / "sejarah"
    head = write(city, root)
    folder = root / head.world_id

    def spoiled(name, change, error, match):
        path = folder / name
        original = path.read_bytes()
        path.write_text(change(original.decode("utf-8")), encoding="utf-8", newline="\n")
        with pytest.raises(error, match=match):
            read_archive(root, head.world_id)
        path.write_bytes(original)

    day = head.eras[0].day
    spoiled(f"events/d{day:04d}.jsonl", lambda t: t.replace('"credits":100', '"credits":999', 1), ArchiveMismatch, "checksum event")
    spoiled(f"snapshots/d{day:04d}.json", lambda t: t.replace('"score": ', '"score": 9', 1), ArchiveMismatch, "checksum snapshot")
    spoiled("manifest.json", lambda t: t.replace('"seed": 42', '"seed": 43', 1), ArchiveMismatch, "checksum manifest")
    (folder / "events" / f"d{day:04d}.jsonl").unlink()
    with pytest.raises(ArchiveMismatch, match="hilang"):
        read_archive(root, head.world_id)
    with pytest.raises(SchemaMismatch, match="mengenal sampai"):
        migrate("state", {"schema_version": SCHEMA_VERSION + 1})
    with pytest.raises(SchemaMismatch, match="tidak ada migrasi"):
        migrate("state", {"schema_version": 0})


def test_old_recordings_are_migrated_explicitly(tmp_path):
    parent = start(tmp_path, **PLANNER)
    store = open_store(parent, FakeClock())
    body = json.loads(store._get("manifest"))
    del body["fork"]
    store._set("manifest", json.dumps({**body, "schema_version": 1}))
    for day, raw in store._db.execute("SELECT day, body FROM checkpoints").fetchall():
        state = {**json.loads(raw), "schema_version": 1}
        for agent in state["agents"].values():
            del agent["paid_decisions"], agent["dues_paid"]
        store._db.execute("UPDATE checkpoints SET body = ? WHERE day = ?", (json.dumps(state), day))
    assert current_manifest(store.manifest()).schema_version == SCHEMA_VERSION
    replay(store)
    store.close()
    assert manifest_of(branch(tmp_path, parent, 5)).schema_version == SCHEMA_VERSION
    root = tmp_path / "sejarah"
    head = write(parent, root)
    child = write(tmp_path / "cabang", root)
    latest = read_archive(root, head.world_id).latest
    assert latest.schema_version == SCHEMA_VERSION and sum(a.paid_decisions for a in latest.agents.values()) > 0
    assert check_link(root, read_archive(root, child.world_id)).startswith("tertaut")

    store = open_store(parent, FakeClock())
    store._db.execute("UPDATE checkpoints SET body = json_set(body, '$.score', 9999) WHERE day = 30")
    store.close()
    with pytest.raises(SchemaMismatch, match="tidak menghasilkan checkpoint"):
        write(parent, tmp_path / "lain")


def test_every_event_kind_has_a_sanitizer():
    assert set(SANITIZERS) == set(_HANDLERS)


@pytest.mark.parametrize("kind", ["ingatan", "generasi"])
def test_private_text_stays_out_of_history_without_breaking_the_replay(tmp_path, kind):
    parent = start(tmp_path, **WORLDS[kind])
    root = tmp_path / "sejarah"
    head = write(parent, root)
    text = "".join(p.read_text(encoding="utf-8") for p in (root / head.world_id).rglob("*") if p.is_file())
    events = events_of(parent)
    private = {e.payload["text"] for e in events if e.kind == "memory_written" and e.payload["kind"] == "pengalaman"}
    private |= {e.payload["text"] for e in events if e.kind == "portrait_written" and e.payload["text"]}
    private |= {e.payload["message"] for e in events if e.kind == "agent_archived"}
    assert private and not any(secret in text for secret in private)
    assert "attempt_id" not in text
    archive = read_archive(root, head.world_id)
    path, engine = create_fork(tmp_path / "pulih", origin_from_archive(archive, 20), {}, FakeClock())
    engine.run_until()
    assert engine.state.day == manifest_of(parent).config.days
    assert not any(m.text == "[privat]" for ms in engine.store.opening().memories.values() for m in ms)
    engine.close()


def test_real_costs_stay_out_of_history(tmp_path, live):
    live.replies += [completion(), completion(refusal="tidak bisa")]
    parent = live.start()
    root = tmp_path / "sejarah"
    head = write_chronicle(parent, root, live.clock, lambda line: None)
    archive = read_archive(root, head.world_id)
    for e in archive.events:
        assert not e.payload.get("cost_ae") and not e.payload.get("reserved_ae")
        assert e.payload.get("reason") != "refusal"
    text = "".join(p.read_text(encoding="utf-8") for p in root.rglob("*.*") if p.is_file() and ".git" not in p.parts)
    assert KEY not in text and "req_cos" not in text and "chatcmpl" not in text
    assert list(head.closed.values()) == ["refused"]


def test_history_repo_accepts_only_listed_files_and_no_secrets(tmp_path, city, monkeypatch):
    project = tmp_path / "proyek"
    project.mkdir()
    (project / "kode.py").write_text("x = 1\n")
    with pytest.raises(ArchiveConflict, match="bukan repo sejarah"):
        write(city, project)
    assert [p.name for p in project.iterdir()] == ["kode.py"]

    root = tmp_path / "sejarah"
    open_chronicle(root)
    for name in ("catatan.txt", "../luar.json", "a-s1-00000000/billing.sqlite", "a-s1-00000000/../x/manifest.json"):
        with pytest.raises(ArchiveConflict, match="tidak ada di daftar"):
            chronicle_module._write(root, name, "isi")
    for text in (KEY, "Authorization: x", "Bearer abcdefghijk", "API_KEY=1"):
        with pytest.raises(SecretFound):
            refuse_secrets("uji", text)
    (root / "asing.txt").write_text("asing")
    subprocess.run(["git", "add", "asing.txt"], cwd=root, check=True)
    with pytest.raises(ArchiveConflict, match="asing.txt"):
        write(city, root)


def test_t10_4_no_automatic_merge_between_histories(tmp_path, city):
    loose = branch(tmp_path, city, 12, {"senate.quorum_percent": 30})
    foreign = [e for e in events_of(loose) if e.day == 13]
    store = open_store(city, FakeClock())
    with pytest.raises(EventConflict, match="milik dunia"):
        store.append(foreign)
    with pytest.raises(ReducerError, match="milik dunia"):
        reduce(store.checkpoint(12), foreign)
    store.close()


def test_imported_technology_passes_the_normal_door(tmp_path):
    skill = load_catalog_file(chronicle_module.Path("akasha/catalog.json")).entries["cadangan_air@2"].skill
    everyone = [h.agent_id for h in load_scenario("pasar_fajar_ketat").households]
    parent = start(tmp_path, skills=[skill], skill_users=everyone)
    root = tmp_path / "sejarah"
    folder = root / write(parent, root).world_id
    assert parse_proposal((folder / "technology" / "cadangan_air@2.json").read_text(encoding="utf-8")) == skill
    with pytest.raises(SkillRejected):
        parse_proposal((folder / "snapshots" / "d0030.json").read_text(encoding="utf-8"))


def test_story_cites_a_recorded_event_for_every_claim(tmp_path, city):
    store = open_store(city, FakeClock())
    manifest, events, opening = store.manifest(), store.events(), store.opening()
    store.close()
    claims = narrate(manifest, events, opening)
    known = {e.event_id for e in events}
    assert len(claims) > 8 and all(set(c.sources) <= known and c.sources for c in claims)
    assert any("Balai Pasar Fajar berdiri" in c.text for c in claims)
    with pytest.raises(ClaimRejected, match="tanpa rujukan"):
        check_claims([Claim(day=1, text="Kota ini bahagia.", sources=[])], known)
    with pytest.raises(ClaimRejected, match="d9999"):
        check_claims([Claim(day=1, text="Ada perang.", sources=["d9999-trade-00-000"])], known)


def test_sanitizing_commutes_with_history(city):
    store = open_store(city, FakeClock())
    opening, events, latest = store.opening(), store.events(), store.checkpoint()
    store.close()
    assert reduce(sanitize_state(opening, False), [sanitize_event(e, False) for e in events]) == sanitize_state(latest, False)


def test_timeline_experiment_and_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    path, _ = create_timeline_design(tmp_path / "experiments", ["pasar_fajar_ketat"], [42], FakeClock())
    rows = run_timelines(path, FakeClock(), lambda line: None)
    assert [r["branch"] for r in rows] == ["tetap", "kuorum", "merata", "beasiswa"]
    assert rows[0]["identical_to_parent"] and not rows[1]["identical_to_parent"]
    text = (path / "decision.md").read_text(encoding="utf-8")
    assert "sama persis dengan rekaman asli" in text and "BERBEDA" not in text
    assert (path / "manifest-a.json").is_file() and (path / "two-histories.md").is_file()

    assert main(["run", "--days", "12", "--until", "10"]) == 0
    assert main(["fork", "--day", "5", "--set", "policy=hoarder"]) == 0
    runs = sorted(p.name for p in (tmp_path / "runs").iterdir())
    parent, child = next(r for r in runs if "cabang" not in r), next(r for r in runs if "cabang" in r)
    assert main(["compare", "--run", parent, "--with", child]) == 0
    assert main(["chronicle", "write", "--run", child]) == 0
    assert main(["chronicle", "verify"]) == 0
    out = capsys.readouterr().out
    assert "policy: baseline menjadi hoarder" in out and "offline, 0 tagihan nyata" in out and ": cocok, " in out
    world = next(p.name for p in (tmp_path / "chronicle").iterdir() if (p / "manifest.json").is_file())
    assert main(["restore", "--world", world, "--day", "8"]) == 0
    assert main(["report"]) == 0
    assert f"cabang dari {world} setelah hari 8" in capsys.readouterr().out
    assert main(["fork", "--run", parent, "--day", "5", "--set", "seed=1"]) == 1
    assert "seed tidak bisa diubah" in capsys.readouterr().err
