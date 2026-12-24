import json

import pytest

from first_commit import netguard
from first_commit.cli import main
from first_commit.models import WorldState
from first_commit.replay import ReplayMismatch, replay
from helpers import make_engine
from helpers import reopen as reopen_engine
from lab_seals import SEALS, SMALL, WORLDS, grow, load_small, seal

EXPECTED = json.loads(SEALS.read_text(encoding="utf-8"))["worlds"]


@pytest.mark.parametrize("name", WORLDS)
def test_lab_worlds_keep_the_seals_taken_before_the_refactor(name):
    engine = grow(name)
    assert seal(engine) == EXPECTED[name]
    replay(engine.store)
    engine.close()


def test_recording_from_the_old_code_replays_without_new_attempts(tmp_path):
    store = load_small(tmp_path / "world.sqlite")
    journal = store._db.execute("SELECT * FROM journal ORDER BY rowid").fetchall()
    result = replay(store)
    assert (result.to_day, result.events) == (8, len(store.events()))
    assert store.checkpoint() == WorldState.model_validate_json((SMALL / "checkpoint.json").read_text(encoding="utf-8"))
    assert store._db.execute("SELECT * FROM journal ORDER BY rowid").fetchall() == journal
    assert replay(store, from_day=4).from_day == 4
    store.close()
    assert not list(tmp_path.glob("billing*"))


def test_old_recording_can_be_continued_and_matches_a_whole_run(tmp_path):
    path = tmp_path / "world.sqlite"
    options = {"seed": 42, "days": 30, **WORLDS["acuan"]}
    engine = make_engine(path, **options)
    engine.run_until(13)
    assert engine.state.log_seq == 1096
    engine.close()
    resumed = reopen_engine(path)
    resumed.run_until()
    assert seal(resumed) == EXPECTED["acuan"]
    resumed.close()


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("order_settled", lambda p: {**p, "reason": "no_bid" if p["reason"] != "no_bid" else None}),
        ("trade_executed", lambda p: {**p, "seller": p["buyer"], "buyer": p["seller"]}),
        ("plan_reused", lambda p: {**p, "age_days": p["age_days"] + 1}),
    ],
)
def test_one_damaged_event_is_found_even_when_totals_look_right(kind, change):
    store = load_small()
    event = next(e for e in store.events() if e.kind == kind and e.day == 5)
    broken = event.model_copy(update={"payload": change(event.payload)})
    store._db.execute("UPDATE events SET body = ? WHERE seq = ?", (broken.model_dump_json(), event.seq))
    assert len(store.events()) == 679 and store.checkpoint().score == 80
    with pytest.raises(ReplayMismatch, match=event.event_id):
        replay(store)
    store.close()


def test_reference_commands_still_give_the_reference_numbers(tmp_path, capsys):
    runs = ["--runs-dir", str(tmp_path)]
    world = ["--scenario", "pasar_fajar_ketat", "--seed", "42", "--days", "30", "--memory", "--seconds-per-day", "0"]
    assert main(["run", *runs, "--mode", "fixture", *world, "--until", "13"]) == 0
    assert "1096 event" in capsys.readouterr().out
    assert main(["resume", *runs, "--run", "latest"]) == 0
    out = capsys.readouterr().out
    assert "2526 event" in out and "skor 285/300" in out
    assert main(["report", *runs, "--run", "latest", "--agent", "h01", "--day", "1"]) == 0
    assert "h01-k0001" in capsys.readouterr().out
    with netguard.offline():
        assert main(["replay", *runs, "--run", "latest", "--offline"]) == 0
        assert main(["replay", *runs, "--run", "latest", "--from-day", "13", "--offline"]) == 0
    out = capsys.readouterr().out
    assert "2526 event identik · 0 tagihan" in out and "1430 event identik · 0 tagihan" in out
