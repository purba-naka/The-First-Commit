"""Melanjutkan dunia yang sudah berjalan dengan aturan baru, dan berhenti di hari terakhir yang ditentukan."""

import hashlib
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from first_commit.chronos import Engine
from first_commit.keeper import Keeper, keep_profile
from first_commit.live import describe_provider
from first_commit.replay import replay
from first_commit.runs import origin_of
from first_commit.settings import Settings
from first_commit.store import RunStore
from first_commit.worlds.natural import build_natural_manifest, things_of, total
from first_commit.worlds.natural_prompt import BUILD_PROMPT, PLAN_PROMPT, SHARE_PROMPT
from first_commit.worlds.natural_types import NaturalConfig
from fake_cosmosin import completion
from helpers import FakeClock
from natural_helpers import happened, make_natural, reply, scripted
from test_keeper import Server

SAVINGS = {"refill": "tabungan", "energy_ae": 6_000_000}
spec = importlib.util.spec_from_file_location("pantau_lanjut", Path(__file__).resolve().parents[1] / "deploy/coba/pantau.py")
pantau = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pantau)


def parent(tmp_path, *answers, days=37, prompt=SHARE_PROMPT, generator="demo", stop=None):
    path = tmp_path / "induk.sqlite"
    engine = make_natural(*answers, path=path, generator=generator, days=days, seed=11, prompt=prompt, **SAVINGS)
    engine.run_until() if stop is None else [engine.next_event() for _ in range(stop)]
    state = engine.state.model_copy(deep=True)
    engine.close()
    return path, state


def carry_on(source, *answers, days=60, prompt=BUILD_PROMPT, generator="demo", path=":memory:", clock=None):
    clock = clock or FakeClock()
    config = NaturalConfig(seed=11, days=days, **SAVINGS)
    made = build_natural_manifest(config, clock.utcnow().isoformat(), "lanjutan", scripted(*answers, generator=generator), describe_provider(None, prompt), origin_of(source))
    return Engine.create(RunStore(path, clock), made, clock)


def test_everything_the_individuals_have_comes_along(tmp_path):
    source, old = parent(tmp_path)
    seal = hashlib.sha256(source.read_bytes()).hexdigest()
    engine = carry_on(source)
    new = engine.state
    assert (old.day, new.day, new.queue[0].day) == (37, 37, 38) and new.world_id != old.world_id
    for name, being in old.beings.items():
        same = new.beings[name]
        for part in ("place_id", "carrying", "plan", "goals", "notes", "facts", "tried", "places_seen", "inbox", "asked_of_me", "resting_until", "known"):
            assert getattr(same, part) == getattr(being, part), (name, part)
    assert (new.places, new.tools, new.marks, new.mail) == (old.places, old.tools, old.marks, old.mail)
    assert set(new.sites) == {"miru", "selo", "gimo"} and not any(any(s.placed.values()) for s in new.sites.values())
    assert all(total(new, item) == total(old, item) for item in things_of(old))
    engine.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == seal


def test_the_next_days_follow_the_new_rules_and_replay_exactly(tmp_path):
    source, _ = parent(tmp_path)
    engine = carry_on(source)
    engine.run_until()
    events = engine.store.events()
    assert (events[0].day, events[0].seq, engine.state.day) == (38, 1, 60)
    assert any(e.kind == "action_done" and e.payload["action"]["kind"] == "build" for e in events)
    assert {e.payload["prompt_version"] for e in events if e.kind == "decision_made"} == {BUILD_PROMPT}
    for day in (0, 37, 45):
        assert replay(engine.store, from_day=day).to_day == 60
    assert all(p["valid"] for p in happened(engine, "decision_made"))
    engine.close()


def test_a_running_plan_goes_on_where_it_was(tmp_path):
    steps = [{"kind": "observe"}, {"kind": "no_op"}, {"kind": "observe"}, {"kind": "no_op"}]
    source, old = parent(tmp_path, reply(1, "a01", {"kind": "set_plan", "steps": steps}), days=3, generator="diam")
    assert old.beings["a01"].plan.position == 2
    engine = carry_on(source, days=5, generator="diam")
    engine.run_until()
    done = happened(engine, "action_done", None, "a01")
    assert [(p["action"]["kind"], p["step"]) for p in done] == [("observe", 2), ("no_op", 3)]
    assert happened(engine, "plan_closed", 5, "a01")[0]["reason"] == "plan_finished"
    engine.close()


def test_stopping_and_starting_changes_nothing_and_the_first_day_is_kept(tmp_path):
    source, _ = parent(tmp_path, days=12)
    straight = carry_on(source, days=18)
    straight.run_until()
    (tmp_path / "anak").mkdir()
    clock, path = FakeClock(), tmp_path / "anak/lanjutan.sqlite"
    engine = carry_on(source, days=18, path=path, clock=clock)
    while engine.next_event() is not None:
        engine.close()
        engine = Engine(RunStore(path, clock), clock)
        engine.store.thin_checkpoints(2, 30)
    assert [e.model_dump() for e in engine.store.events()] == [e.model_dump() for e in straight.store.events()]
    assert engine.store.opening().day == 12 and replay(engine.store).from_day == 12
    engine.close()
    straight.close()


def test_what_cannot_be_continued_is_refused(tmp_path):
    source, _ = parent(tmp_path, prompt=PLAN_PROMPT, days=3)
    with pytest.raises(ValueError, match="tidak bisa dilanjutkan"):
        carry_on(source)
    (tmp_path / "lain").mkdir()
    half, _ = parent(tmp_path / "lain", days=4, stop=8)
    with pytest.raises(ValueError, match="belum ditutup"):
        origin_of(half)


def test_the_keeper_continues_once_and_stops_on_the_last_day(tmp_path):
    source, old = parent(tmp_path, days=5)
    clock, said = FakeClock(), []
    options = {"fixture": scripted(generator="demo"), "log": said.append, "prompt_version": BUILD_PROMPT, "last_day": 9, "continue_from": source}
    for _ in range(3):
        keeper = Keeper(tmp_path / "runs", "lanjut", 11, 1, clock, None, **options)
        for _ in range(6):
            turn = keeper.turn()
            clock.sleep(61)
    assert turn.note == "selesai: hari terakhir, 9"
    with RunStore.read_only(tmp_path / "runs/lanjut/world.sqlite") as store:
        manifest, events = store.manifest(), store.events()
        assert store.checkpoint().day == 9 and manifest.origin.day == 5 and manifest.origin.world_id == old.world_id
    assert sorted({e.day for e in events}) == [6, 7, 8, 9]
    assert sum("melanjutkan" in line for line in said) == 1


def test_the_budget_switch_works_for_one_world_and_needs_a_last_day():
    big = {"run_cap_usd": 15, "cycle_cap_usd": 40, "run_cap_calls": 100_000, "minutes_per_day": "0.1"}
    assert any("batas satu dunia" in e for e in keep_profile(Settings(**big, last_day=250)).errors)
    assert any("LAST_DAY" in e for e in keep_profile(Settings(**big, budget_off=True)).errors)
    assert keep_profile(Settings(**big, budget_off=True, last_day=250)).errors == []
    assert any("batas satu dunia" in e for e in keep_profile(Settings(**{**big, "run_cap_usd": 61, "cycle_cap_usd": 200}, budget_off=True, last_day=250)).errors)


def test_the_monitor_shows_both_parts_as_one_world(tmp_path, monkeypatch):
    monkeypatch.setattr(pantau, "service_state", lambda: "active")
    source, old = parent(tmp_path)
    folder = tmp_path / "lanjutan"
    folder.mkdir()
    engine = carry_on(source, days=50, path=folder / "world.sqlite")
    states = {}
    while engine.next_event() is not None:
        states[engine.state.day] = engine.state.model_copy(deep=True)
    engine.close()
    view = pantau.View(pantau.World(folder, folder / "x.sqlite", before=source), 250)
    view.world.refresh()
    view.world.refresh()
    assert view.world.trouble == "" and sorted(view.world.days) == list(range(1, 51)) and view.world.joined == 37
    for day, real in {37: old, **states}.items():
        now = view.world.days[day]
        assert now["bags"] == {n: b.carrying for n, b in real.beings.items()} and now["at"] == {n: b.place_id for n, b in real.beings.items()}
        assert now["tools"] == {n: t.model_dump(mode="json") for n, t in real.tools.items()}
        assert now["stock"] == {n: p.stock for n, p in real.places.items()}
    for page in pantau.PAGES:
        view.page = page
        text = " ".join("".join(part for part, _ in line) for line in view.frame(124, 44))
        assert "Hari 50 dari 250" in text
    view.page = "dunia"
    assert "aturan baru sejak hari 38" in "".join(part for line in view.frame(124, 44) for part, _ in line)


def test_a_world_without_a_parent_has_the_same_identity_as_before():
    engine = make_natural(days=2, prompt=SHARE_PROMPT, **SAVINGS)
    body = json.loads(engine.manifest.model_dump_json())
    assert body["origin"] is None and engine.manifest.content_sha256[:8] == engine.manifest.world_id.split("-")[-1]
    engine.close()


@pytest.fixture
def free(tmp_path):
    """Dunia live tiruan dengan rem biaya dilepas."""
    server = Server(tmp_path)
    server.changes = {"budget_off": True, "last_day": 9, "run_cap_usd": Decimal(15), "cycle_cap_usd": Decimal(40)}
    return server


def test_without_the_brake_only_the_last_day_ends_the_world(free):
    keeper = free.keeper(minutes=1)
    keeper.last_day = 9
    for _ in range(60):
        turn = keeper.turn()
        free.clock.sleep(61)
    assert turn.note == "selesai: hari terakhir, 9" and len(free.fake.posts) == 90


def test_the_quality_and_provider_guards_stay_without_the_brake(free):
    free.fake.default = completion(content="bukan jawaban")
    keeper = free.keeper(minutes=1)
    notes = []
    for _ in range(40):
        notes.append(keeper.turn().note)
        free.clock.sleep(61)
    assert "di bawah 80%" in notes[-1] and len(free.fake.posts) == 50
