import json
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit.bias import check_bias, render_bias
from first_commit.chronos import LEDGER_NAME
from first_commit.cli import main
from first_commit.costs import read_standing
from first_commit.live import LiveAccess
from first_commit.observer import HISTORY, daily_observer, history, natural_report, render_day, render_summary, summarize
from first_commit.runs import create_natural_run
from first_commit.scenario import load_natural_fixture
from first_commit.settings import Settings
from first_commit.store import RunStore
from first_commit.worlds.natural_types import NaturalConfig
from helpers import FakeClock
from natural_helpers import make_natural, reply, scripted

NO_OP = {"kind": "no_op"}


def report_of(*answers, **config):
    engine = make_natural(*answers, **{"days": 5, **config})
    engine.run_until()
    found = natural_report(engine.store)
    events, manifest = engine.store.events(), engine.manifest
    engine.close()
    return found["summary"], found["rows"], events, manifest


def row(rows, day, agent_id):
    return next(r for r in rows if (r["day"], r["agent_id"]) == (day, agent_id))


@pytest.fixture(scope="module")
def demo():
    return report_of(demo=True, days=30, seed=42)


def test_every_being_has_one_status_for_every_day(demo):
    summary, rows, _, manifest = demo
    assert len(rows) == 300 == len({(r["day"], r["agent_id"]) for r in rows}) == len({r["event_id"] for r in rows})
    whole = summary["everyone"]
    assert (whole["days"], whole["opportunities"], whole["valid_decisions"]) == (300, 217, 216)
    assert whole["opportunities"] + whole["sleeping_days"] + whole["plan_steps"] == 300
    assert {r["run_id"] for r in rows} == {manifest.run_id} and {r["world_id"] for r in rows} == {manifest.world_id}
    assert "contoh sintetis" in summary["source"]


def test_the_two_quiet_days_of_the_guide_stay_different(demo):
    _, rows, _, _ = demo
    keys = (
        "eligible", "opportunity_id", "decision_id", "prior_decision_id", "request_outcome", "action_source", "day_status",
        "wake_day",
    )
    assert [row(rows, 3, "a03")[k] for k in keys] == [False, None, None, "a03-d002", None, "none", "resting", 4]
    assert [row(rows, 3, "a07")[k] for k in keys] == [
        True, "a07-d003-o1", "a07-d003", None, "budget_denied", "none", "deferred", None,
    ]
    assert row(rows, 3, "a07")["exposure"]["delivery"] == "tidak_dikirim"
    assert row(rows, 3, "a07")["exposure"]["sent"] == [] != row(rows, 3, "a07")["exposure"]["available"]
    assert row(rows, 4, "a03")["eligible"] and row(rows, 4, "a03")["agent_triggers"] == ["woke"]


def test_the_demo_has_one_changed_goal_and_someone_without_any(demo):
    summary, rows, events, _ = demo
    changes = [c for r in rows for c in r["personal"]]
    assert [c["op"] for c in changes if "-g" in c["id"]] == ["create", "revise"]
    assert sum(a["goal_changes"] == 0 for a in summary["agents"].values()) == 9
    named = {e.event_id for e in events}
    for r in rows:
        for part in (r["decision"], r["execution"], *r["personal"]):
            assert part is None or part["event_id"] in named
        assert r["cause_id"] is None or r["cause_id"] in named
        if r["execution"]:
            assert r["execution"]["cause_id"] in named


def test_shares_name_both_numbers_and_an_empty_whole_is_not_zero_percent():
    answers = [reply(1, "a01", NO_OP, outcome="refused"), reply(1, "a02", NO_OP, outcome="filtered")]
    summary, _, _, _ = report_of(*answers, days=1)
    whole = summary["everyone"]
    assert whole["refused_or_filtered"] == {"count": 2, "of": 10, "percent": 20.0}
    assert "ditolak atau terfilter 2/10 dari yang terkirim" in render_summary(summary)
    blocked, _, _, _ = report_of(*(reply(1, f"a{i:02d}", outcome="local_block") for i in range(1, 11)), days=1)
    assert blocked["everyone"]["local_blocks"] == 10
    assert blocked["everyone"]["refused_or_filtered"] == {"count": 0, "of": 0, "percent": None}
    text = render_summary(blocked)
    assert "ditolak atau terfilter N/A" in text and "0%" not in text


def test_failures_are_counted_per_kind_so_an_average_cannot_hide_them():
    broken = {"action": {"kind": "set_plan", "steps": ["take"]}, "goal_changes": [], "memory_note": None}
    answers = [reply(1, "a01", decision=broken), reply(1, "a02", decision="bukan json")]
    answers += [reply(1, "a03", decision={**broken, "action": {"kind": "curi rahasia"}}), reply(1, "a04", NO_OP, outcome="refused")]
    summary, _, _, _ = report_of(*answers, days=1)
    assert summary["tried"] == {
        "no_op": {"valid": 6, "tried": 6}, "set_plan": {"valid": 0, "tried": 1}, "tidak terbaca": {"valid": 0, "tried": 2},
    }
    text = render_summary(summary)
    assert "set_plan 0/1" in text and "curi" not in text


def test_a_lost_race_is_a_valid_choice_with_a_conflict():
    take = {"kind": "take", "item": "water"}
    summary, rows, _, _ = report_of(*(reply(day, who, take) for day in (1, 2) for who in ("a04", "a07")))
    lost = next(r for r in rows if r["execution"] and r["execution"]["status"] == "conflict")
    assert (lost["day"], lost["decision"]["valid"], lost["execution"]["changes"]) == (2, True, {})
    assert summary["everyone"]["conflicts"] == 1


def test_a_failed_review_and_the_old_step_are_reported_apart():
    steps = {"kind": "set_plan", "steps": [NO_OP] * 3, "review_after_days": 1}
    _, rows, events, manifest = report_of(reply(1, "a01", steps), reply(2, "a01", outcome="budget_denied"))
    found = row(rows, 2, "a01")
    assert (found["request_outcome"], found["action_source"], found["day_status"]) == (
        "budget_denied", "standing_plan", "following_plan",
    )
    assert (found["execution"]["from_decision"], found["prior_decision_id"]) == ("a01-d001", "a01-d001")
    text = render_day(manifest, events, "a01", 2)
    assert "budget_denied" in text and "rencana a01-p001 langkah 1" in text
    choices = summarize(manifest, rows)["agents"]["a01"]["no_op_choices"]
    assert choices["count"] == sum(r["agent_id"] == "a01" and r["action_source"] == "decision" and r["day"] != 1 for r in rows)


def test_t11_thirty_quiet_days_are_a_result_and_no_chance_is_not():
    engine = make_natural(days=30)
    engine.run_until()
    quiet = natural_report(engine.store)["summary"]["everyone"]
    assert engine.state.flow["water"].used == 0 and all(
        b.carrying == {"water": 1, "fiber": 1} for b in engine.state.beings.values()
    )
    engine.close()
    assert quiet["no_op_choices"] == {"count": 300, "of": 300, "percent": 100.0}
    assert (quiet["goal_changes"], quiet["note_changes"]) == (0, 0)
    assert quiet["reading"] == "pilihan dapat dibaca dari keputusan sah"
    unheard, rows, _, _ = report_of(days=30, energy_ae=0)
    whole = unheard["everyone"]
    assert (whole["valid_decisions"], whole["requests_sent"], whole["budget_denied"]["count"]) == (0, 0, 300)
    assert whole["no_op_choices"] == {"count": 0, "of": 0, "percent": None}
    assert whole["reading"] == "tidak cukup bukti untuk menilai pilihan"
    assert {r["day_status"] for r in rows} == {"deferred"}


def test_contact_shows_three_separate_kinds_of_evidence():
    long = {"kind": "set_plan", "steps": [NO_OP] * 3}
    answers = [
        reply(1, "a01", {"kind": "leave_mark", "text": "jejak-pribadi"}),
        reply(1, "a05", long),
        reply(5, "a05", {"kind": "move", "direction": 1, "steps": 1}),
    ]
    _, _, events, manifest = report_of(*answers)
    text = render_day(manifest, events, "a01", 1)
    name = "tanda-a01-d001 dari a01 hari 1"
    assert f"{name} · tersedia bagi a05 hari 2 · tidak masuk permintaan · tindakan a05 hari itu no_op" in text
    assert f"{name} · tersedia bagi a05 hari 5 · masuk permintaan · tindakan a05 hari itu move" in text
    assert f"{name} · tersedia bagi a05 hari 5 · masuk permintaan" in render_day(manifest, events, "a05", 5)
    assert "urutan waktu bukan bukti motif" in text and "jejak-pribadi" not in text
    alone = [reply(1, "a01", {"kind": "leave_mark", "text": "x"}), reply(1, "a05", {"kind": "move", "direction": 1, "steps": 1})]
    _, _, events, manifest = report_of(*alone, days=2)
    assert "tanda-a01-d001 belum tersedia bagi siapa pun" in render_day(manifest, events, "a01", 1)


def test_a_day_can_be_followed_from_what_was_there_to_what_came_after(demo):
    _, _, events, manifest = demo
    text = render_day(manifest, events, "a05", 5)
    for label in ("tersedia", "kesempatan", "permintaan", "keputusan", "tindakan", "akibat", "pribadi", "biaya", "berikutnya", "belum tahu"):
        assert f"\n{label:<12}" in text, label
    assert "masuk permintaan a05 hari 6" in text
    asleep = render_day(manifest, events, "a03", 3)
    assert "tidak ada, resting dari keputusan a03-d002" in asleep and "bangun hari 4" in asleep
    denied = render_day(manifest, events, "a07", 3)
    assert "tidak_dikirim" in denied and "apa yang akan dipilih bila permintaan sampai" in denied
    with pytest.raises(LookupError, match="a99"):
        render_day(manifest, events, "a99", 1)


def test_every_day_of_every_being_can_be_shown(demo):
    _, _, events, manifest = demo
    shown = [render_day(manifest, events, who, day) for who in ("a01", "a04", "a07") for day in range(1, 31)]
    assert any("pilihan move (direction" in text for text in shown)
    assert any("pilihan set_plan langkah observe" in text for text in shown)
    assert not any("contoh pesan" in text or "contoh tanda" in text for text in shown)


def test_the_audit_day_is_drawn_from_the_seed_before_the_run():
    first, second = (make_natural(demo=True, seed=42, days=30) for _ in range(2))
    assert first.manifest.audit == second.manifest.audit
    drawn = {tuple(make_natural(seed=seed, days=30).manifest.audit.values()) for seed in range(20)}
    assert len(drawn) > 10
    first.close()
    second.close()


def test_the_public_history_keeps_private_words_out(tmp_path):
    answers = [
        reply(1, "a01", {"kind": "leave_mark", "text": "kata-tanda"}, [{"op": "create", "text": "kata-tujuan"}]),
        reply(1, "a05", {"kind": "say", "target_id": "a01", "text": "kata-pesan"}, note={"op": "write", "text": "kata-catatan"}),
    ]
    engine = make_natural(*answers, days=3, path=tmp_path / "world.sqlite", observer=daily_observer(tmp_path))
    engine.run_until(1)
    first = json.loads((tmp_path / HISTORY).read_text(encoding="utf-8"))
    assert len(first["rows"]) == 10
    engine.run_until()
    engine.close()
    text = (tmp_path / HISTORY).read_text(encoding="utf-8")
    assert len(json.loads(text)["rows"]) == 30
    assert "kata-" not in text and "kata-" not in (tmp_path / "report.json").read_text(encoding="utf-8")


def test_the_observer_can_only_read(tmp_path):
    failures = []

    def meddle(view):
        for attempt in (
            lambda: setattr(view, "paused", True),
            lambda: view.journal_open("a01-d099", "fixture"),
            lambda: view._db.execute("DELETE FROM events"),
        ):
            try:
                attempt()
            except Exception as error:
                failures.append(type(error).__name__)

    plain, watched = make_natural(demo=True, days=3), make_natural(
        demo=True, days=3, path=tmp_path / "world.sqlite", observer=meddle
    )
    for engine in (plain, watched):
        engine.run_until()
    assert failures == ["OperationalError"] * 9
    assert plain.store.events() == watched.store.events() and plain.state == watched.state
    plain.close()
    watched.close()


def test_observer_sees_only_committed_days(tmp_path):
    seen = []
    engine = make_natural(
        demo=True, days=4, path=tmp_path / "world.sqlite",
        observer=lambda view: seen.append((view.checkpoint().day, view.events()[-1].kind)),
    )
    engine.run_until()
    engine.close()
    assert seen == [(day, "item_done") for day in range(1, 5)]


def test_watching_editing_or_breaking_the_report_changes_nothing():
    fixture = load_natural_fixture("natural_observe_demo")
    found = check_bias(NaturalConfig(seed=42, days=12), fixture, FakeClock())
    assert {name: r["differences"] for name, r in found["same"].items()} == {
        "pengamat hidup": [], "teks laporan diubah": [], "laporan gagal ditulis": [],
    }
    assert found["same"]["laporan gagal ditulis"]["observer_error"] == "hari 12: OSError"
    order, place = found["sensitive"]["urutan opsi dibalik"], found["sensitive"]["posisi awal diundi ulang"]
    assert order["bodies_changed"] == found["decisions"] and order["decisions_changed"] == 0
    assert place["bodies_changed"] and place["decisions_changed"]
    text = render_bias(found, fixture)
    assert "| pengamat hidup | identik |" in text and "BERBEDA" not in text


def test_requests_on_the_wire_are_the_same_with_and_without_an_observer(tmp_path):
    wires, clock = [], FakeClock()
    for name, observer in (("mati", None), ("hidup", daily_observer(tmp_path / "hidup" / "alam"))):
        server = FakeCosmosin()
        server.default = completion(content={"action": NO_OP, "goal_changes": [], "memory_note": None})
        settings = Settings(
            model=MODEL, live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr(KEY), run_cap_calls=100,
        )
        access = LiveAccess(settings, server.client(), tmp_path / name / "billing.sqlite")
        config = NaturalConfig(mode="live", days=3, energy_ae=50_000)
        path, engine = create_natural_run(tmp_path / name, config, clock, None, access, "alam", observer)
        engine.run_until()
        assert engine.observer_error is None
        attempts = [(a["decision_id"], a["reserved_ae"], a["actual_ae"]) for a in engine.ledger.statement()["attempts"]]
        wires.append(([(h["Idempotency-Key"], body) for h, body, _ in server.posts], attempts, engine.store.events()))
        engine.close()
        server.close()
    assert wires[0] == wires[1] and len(wires[0][0]) == 30
    assert (tmp_path / "hidup" / "alam" / HISTORY).is_file()


def test_cost_then_and_now_are_kept_apart(tmp_path):
    path, engine = create_natural_run(
        tmp_path, NaturalConfig(days=2), FakeClock(), scripted(reply(1, "a01", outcome="unavailable")), run_id="biaya"
    )
    engine.run_until()
    engine.close()
    with RunStore.read_only(path / "world.sqlite") as view:
        blind = row(history(view.manifest(), view.events()), 1, "a01")["cost"]
        known = row(natural_report(view, read_standing(path / LEDGER_NAME, "biaya"))["rows"], 1, "a01")["cost"]
    assert blind["now"] == "tidak diketahui"
    assert blind["then"] == known["then"] and known["then"]["billing_status"] == "unknown"
    assert (known["now"]["final_ae"], known["now"]["held_ae"]) == (0, known["then"]["reserved_ae"])


def test_cli_shows_the_summary_one_day_and_the_checks(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    world = ["run", "--world", "natural", "--guidance", "observe", "--mode", "fixture", "--fixtures", "natural_observe_demo"]
    assert main([*world, "--seed", "42", "--days", "6", "--until", "3"]) == 0
    assert "sumber contoh sintetis" in capsys.readouterr().out
    assert main(["resume"]) == 0
    assert "catatan status 60" in capsys.readouterr().out
    assert main(["report"]) == 0
    assert "hari audit pilihan undian" in capsys.readouterr().out
    assert main(["report", "--agent", "a03", "--day", "3"]) == 0
    assert capsys.readouterr().out.startswith("a03 · hari 3 · tidur")
    assert main(["report", "--agent", "h01", "--day", "3"]) == 1
    assert "h01" in capsys.readouterr().err
    assert main(["natural-checks", "--days", "3", "--to", "cek"]) == 0
    assert "tidak mengubah dunia" in capsys.readouterr().out and (tmp_path / "cek" / "bias_checks.md").is_file()


def test_estimate_counts_the_worst_case_without_sending(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    ask = ["estimate", "--model", MODEL, "--days", "30", "--run-cap-usd", "0.05", "--max-calls", "5"]
    assert main(ask) == 0
    text = capsys.readouterr().out
    assert "300 permintaan" in text and "terjangkau pasti      5 dari 300" in text and "belum menjamin" in text
    assert main([*ask[:-4], "--run-cap-usd", "5", "--max-calls", "300"]) == 0
    assert "terjangkau pasti      300 dari 300" in capsys.readouterr().out
    assert main(["estimate", "--model", "tidak-ada"]) == 1
    assert list(tmp_path.iterdir()) == []
