import json
import threading

import pytest

from fake_cosmosin import completion, failure
from first_commit import cli as cli_module
from first_commit.agents import observe
from first_commit.aether import AttemptKey, Denied, Ledger, LedgerError
from first_commit.cli import main
from first_commit.costs import at_decision, billing_view, current, read_standing
from first_commit.live import LiveNotReady, reconcile
from first_commit.models import TokenLimits, Usage
from first_commit.providers import NotSent
from first_commit.providers.cosmosin import HttpReply, interpret, request_key
from first_commit.providers.fixture import FIXTURE_LIMITS, FIXTURE_PRICE
from first_commit.replay import replay
from first_commit.report import build_report, render_statement, render_summary
from first_commit.runs import open_store, reopen
from first_commit.selfhood import measure_selfhood
from test_context import Bench, bench, decisions  # noqa: F401

USAGE = {
    "prompt_tokens": 900,
    "completion_tokens": 120,
    "prompt_tokens_details": {"cached_tokens": 0},
    "completion_tokens_details": {"reasoning_tokens": 0},
    "cost": 0.000101,
}


def billed(status, code, **usage):
    reply = failure(status, code)
    reply["body"]["usage"] = {**USAGE, **usage}
    return reply


def first(bench, reply, **options):
    bench.server.replies = [reply]
    engine = bench.create(**options)
    engine.run_until(1)
    row = engine.ledger.statement()["attempts"][0]
    made = decisions(engine)[0]
    return engine, made, (row["status"], row["actual_ae"]), engine.ledger.stop_reason


@pytest.mark.parametrize(
    ("reply", "outcome", "billing", "stopped"),
    [
        (billed(503, "model_unavailable"), "unavailable", ("settled", 101), None),
        (billed(429, "model_rate_limited"), "rate_limited", ("settled", 101), None),
        (billed(400, "content_blocked"), "filtered", ("settled", 101), None),
        (billed(401, "invalid_api_key"), "unavailable", ("settled", 101), "provider invalid_api_key"),
        (billed(500, "kode_baru"), "unknown", ("settled", 101), None),
        (billed(503, "model_unavailable", cost=0.00005), "unavailable", ("unknown", None), None),
        (failure(503, "model_unavailable"), "unavailable", ("settled", 0), None),
        (failure(500, "kode_baru"), "unknown", ("unknown", None), None),
        (billed(503, "model_unavailable", completion_tokens=None), "unavailable", ("unknown", None), None),
        (billed(503, "model_unavailable", prompt_tokens="rusak"), "unavailable", ("unknown", None), None),
        (completion(refusal="tidak"), "refused", ("settled", 101), None),
        (completion('{"action":"set_pl', finish="content_filter"), "filtered", ("settled", 101), None),
        (completion(finish="content_filter", usage=False), "filtered", ("unknown", None), "anomali metering_missing"),
    ],
)
def test_the_bill_follows_evidence_not_the_status_code(bench, reply, outcome, billing, stopped):  # noqa: F811
    engine, made, found, stop = first(bench, reply)
    assert (made["outcome"], found, stop) == (outcome, billing, stopped)
    assert made["applied_action"] == "fallback" and len(bench.server.posts) == 1
    if found[0] == "unknown":
        standing = engine.ledger.standing("run")["run/h01-k0001-a1"]
        assert standing["held_ae"] == engine.ledger.statement()["cycles"][0]["held_ae"] > 0
    assert engine.ledger.audit() == []
    engine.close()


def test_partial_evidence_is_kept_for_the_operator():
    reply = billed(503, "model_unavailable", completion_tokens=None)
    found = interpret(HttpReply(503, "req", json.dumps(reply["body"]).encode()))
    assert found.usage is None and "$0.000101" in found.billing_basis
    free = interpret(HttpReply(503, "req", json.dumps(failure(503, "model_unavailable")["body"]).encode()))
    assert free.billing_basis == "kontrak_error_gratis" and free.usage.output_tokens == 0


def test_the_basis_of_each_settlement_is_recorded(bench):  # noqa: F811
    engine, *_ = first(bench, failure(503, "model_unavailable"))
    assert engine.ledger.standing("run")["run/h01-k0001-a1"]["basis"] == "kontrak_error_gratis"
    engine.close()


def test_error_bill_above_the_reservation_is_booked_and_stops(bench):  # noqa: F811
    engine, _, found, stop = first(bench, billed(503, "model_unavailable", cost=0.01))
    assert found == ("settled", 10_000) and stop.startswith("anomali")
    kinds = {a["kind"] for a in engine.ledger.statement()["anomalies"]}
    assert "over_reservation" in kinds
    engine.close()


GENERATION = {
    "request_id": "req_cos_1",
    "final_state": "completed",
    "tokens_prompt": 900,
    "tokens_cached": 0,
    "tokens_completion": 120,
    "total_cost": 0.000101,
}


def test_history_keeps_what_was_known_and_the_projection_shows_today(bench):  # noqa: F811
    bench.server.replies = [{"drop": True, "body": {}}]
    engine = bench.create()
    engine.run_until(1)
    events, attempt_id = engine.store.events(), "run/h01-k0001-a1"
    reserved = engine.ledger.attempt(attempt_id)["reserved_ae"]
    assert at_decision(events) == {"final_ae": 0, "held_ae": reserved} and reserved > 200

    def views():
        standing = read_standing(bench.ledger_path, "run", bench.clock)
        report = build_report(engine.manifest, events, standing=standing)["summary"]
        row = measure_selfhood(engine.manifest, events, "tanpa", standing)
        return standing, report, (row["cost_ae"], row["held_ae"])

    standing, report, selfhood = views()
    assert (report["cost_ae"], report["held_ae"]) == (0, reserved) and selfhood == (0, reserved)
    access = bench.access()
    assert reconcile(access, engine.ledger, attempt_id) is None
    bench.server.generations[request_key(attempt_id)] = {**GENERATION, "total_cost": None}
    assert reconcile(access, engine.ledger, attempt_id) is None
    assert current(views()[0])["held_ae"] == reserved
    bench.server.generations[request_key(attempt_id)] = GENERATION
    assert [reconcile(access, engine.ledger, attempt_id) for _ in range(2)] == [101, 101]

    standing, report, selfhood = views()
    assert (report["cost_ae"], report["held_ae"]) == (0, reserved)
    assert (report["cost_now"]["final_ae"], report["cost_now"]["held_ae"]) == (101, 0) and selfhood == (101, 0)
    row = billing_view("run", events, standing)[0]
    assert (row["ledger_id"], row["then"]["status"], row["now"]["status"]) == (attempt_id, "unknown", "settled")
    assert row["now"]["updated_at"]
    text = render_summary(build_report(engine.manifest, events, standing=standing))
    assert f"0 Æ final, {reserved} Æ tertahan" in text and "101 Æ final, 0 Æ tertahan, diperbarui" in text
    assert engine.store.events() == events
    replay(engine.store)
    engine.close()


def test_missing_ledger_is_reported_as_unknown_and_never_created(bench, tmp_path):  # noqa: F811
    engine = bench.create()
    engine.run_until(2)
    path, events, manifest = tmp_path / "tidak-ada.sqlite", engine.store.events(), engine.manifest
    engine.close()
    assert read_standing(path, "run") is None and not path.exists()
    text = render_summary(build_report(manifest, events))
    assert "tidak diketahui, ledger tidak dibuka" in text
    bench.ledger_path.rename(tmp_path / "disimpan.sqlite")
    store = open_store(bench.runs / "run", bench.clock)
    replay(store)
    store.close()
    assert not bench.ledger_path.exists()


def test_cash_and_allocation_quota_are_two_numbers(tmp_path, bench):  # noqa: F811
    ledger = Ledger(tmp_path / "b.sqlite", "live", bench.clock)
    ledger.open_cycle("c", bench.clock.utcnow(), 30, 100_000)
    for pool, percent in (("life", 60), ("research", 25), ("reserve", 15)):
        ledger.allocate("c", "pool", pool, 100_000 * percent // 100)
    for name in ("a", "b"):
        ledger.allocate("c", "world", name, 50_000)
        ledger.allocate("c", "run", name, 50_000, parent=name)
        ledger.allocate("c", "agent", f"{name}/h01", 50_000, parent=name)
        key = AttemptKey(f"{name}/k", "k", "life", name, name, f"{name}/h01")
        ledger.reserve(key, FIXTURE_PRICE, FIXTURE_LIMITS)
        ledger.mark_sent(key.attempt_id)
        ledger.settle(key.attempt_id, Usage(input_tokens=1010))
    room = ledger.capacity()
    assert (room["cash_ae"], room["promised_ae"], room["unpromised_ae"]) == (99_798, 100_000, 0)
    with pytest.raises(LedgerError, match=r"sisa induk 0 Æ, sedangkan kas siklus masih 99798 Æ"):
        ledger.allocate("c", "world", "c", 1_000)
    text = render_statement(ledger.statement(), [])
    assert "kas 99798 Æ" in text and "kuota alokasi baru 0 Æ" in text and "sudah dijanjikan" in text
    assert ledger.tightest("life", "a", "a", "a/h01") == ("world", 49_899)
    assert [p["limit_ae"] for p in room["pools"]] == [60_000, 25_000, 15_000]
    ledger.close()


def test_two_threads_cannot_share_the_last_reservation(tmp_path, bench):  # noqa: F811
    path = tmp_path / "b.sqlite"
    ledger = Ledger(path, "live", bench.clock)
    ledger.open_cycle("c", bench.clock.utcnow(), 30, 700)
    ledger.allocate("c", "pool", "life", 700)
    ledger.allocate("c", "world", "w", 700)
    ledger.allocate("c", "run", "r", 700, parent="w")
    for agent in ("h01", "h02"):
        ledger.allocate("c", "agent", f"w/{agent}", 350, parent="w")
    limits, results, gate = TokenLimits(max_input_tokens=1000, max_output_tokens=100), [], threading.Barrier(8)

    def rush(index):
        mine = Ledger(path, "live", bench.clock)
        gate.wait()
        try:
            mine.reserve(AttemptKey(f"k{index}", "k", "life", "w", "r", f"w/h0{1 + index % 2}"), FIXTURE_PRICE, limits)
            results.append("ok")
        except Denied as denied:
            results.append(denied.reason)
        mine.close()

    threads = [threading.Thread(target=rush, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count("ok") == 2 and ledger.available() == 700 - 2 * 260
    assert ledger.audit() == []
    ledger.close()


class Crash(Exception):
    pass


@pytest.mark.parametrize(
    ("moment", "status", "outcome", "posts"),
    [("reserve", "released", "unknown", 0), ("sent", "unknown", "unknown", 0),
     ("answer", "settled", "unknown", 1), ("commit", "settled", "ok", 1)],
)
def test_restart_at_every_moment_never_pays_or_sends_twice(bench, moment, status, outcome, posts):  # noqa: F811
    engine = bench.create()
    gateway = engine.cortex.provider

    def crash(*args, **kwargs):
        raise Crash

    if moment == "reserve":
        gateway.ledger.mark_sent = crash
    elif moment == "sent":
        gateway.transport.send = crash
    elif moment == "answer":
        engine.store.journal_resolve = crash
    else:
        original = engine.store.append
        engine.store.append = lambda events, checkpoint=None: (
            crash() if events[0].phase == "decision" else original(events, checkpoint)
        )
    with pytest.raises(Crash):
        engine.run_until(1)
    engine.close()
    engine = reopen(bench.runs / "run", bench.clock, bench.access())
    engine.run_until(1)
    rows = engine.ledger.statement()["attempts"]
    assert len(rows) == 1 and rows[0]["status"] == status and len(bench.server.posts) == posts
    assert decisions(engine)[0]["outcome"] == outcome
    assert engine.ledger.audit() == []
    replay(engine.store)
    engine.close()


def test_request_carries_a_stable_idempotency_key(bench):  # noqa: F811
    engine = bench.create()
    engine.run_until(1)
    headers = {k.lower(): v for k, v in bench.server.posts[0][0].items()}
    assert headers["idempotency-key"] == request_key("run/h01-k0001-a1")
    engine.close()


def test_failed_reconciliation_keeps_the_money_held(bench):  # noqa: F811
    bench.server.replies = [{"drop": True, "body": {}}]
    engine = bench.create()
    engine.run_until(1)
    held = engine.ledger.statement()["cycles"][0]["held_ae"]
    access = bench.access()
    bench.server.close()
    with pytest.raises((LiveNotReady, NotSent)):
        reconcile(access, engine.ledger, "run/h01-k0001-a1")
    assert engine.ledger.statement()["cycles"][0]["held_ae"] == held > 0
    engine.close()


def test_a_cycle_change_between_reserve_and_send_stops_the_request(tmp_path, bench):  # noqa: F811
    ledger = Ledger(tmp_path / "b.sqlite", "live", bench.clock)
    ledger.open_cycle("c", bench.clock.utcnow(), 30, 1_000)
    ledger.allocate("c", "pool", "life", 1_000)
    ledger.allocate("c", "world", "w", 1_000)
    ledger.allocate("c", "run", "r", 1_000, parent="w")
    ledger.allocate("c", "agent", "w/h01", 1_000, parent="w")
    ledger.reserve(AttemptKey("k", "k", "life", "w", "r", "w/h01"), FIXTURE_PRICE, FIXTURE_LIMITS)
    bench.clock.elapsed += 31 * 86_400
    with pytest.raises(Denied, match="siklus_berganti"):
        ledger.mark_sent("k")
    assert ledger.attempt("k")["status"] == "released"
    ledger.close()


def test_gateway_refuses_owners_without_api_rights(bench):  # noqa: F811
    engine = bench.create()
    engine.run_until(1)
    state = engine.state
    result = engine.cortex.provider.decide("h02-k0002", observe(state, "h02"))
    assert (result.outcome, result.reason) == ("local_block", "pemilik_tanpa_izin_api")
    assert len(bench.server.posts) == 1
    engine.close()


def test_cli_report_and_billing_agree_after_late_settlement(bench, monkeypatch, capsys):  # noqa: F811
    monkeypatch.chdir(bench.root)
    monkeypatch.setattr(cli_module, "live_access", lambda: bench.access())
    bench.server.replies = [{"drop": True, "body": {}}]
    assert main(["run", "--mode", "live", "--scenario", "pasar_fajar_ketat", "--days", "2"]) == 0
    run_id = next(p.name for p in bench.runs.iterdir())
    bench.server.generations[request_key(f"{run_id}/h01-k0001-a1")] = GENERATION
    assert main(["reconcile"]) == 0
    capsys.readouterr()
    assert main(["report"]) == 0
    assert "biaya terkini" in capsys.readouterr().out
    assert main(["report", "--agent", "h01", "--day", "1"]) == 0
    assert "terkini     101 Æ final, 0 Æ tertahan · status settled" in capsys.readouterr().out
    assert main(["billing", "--live"]) == 0
    out = capsys.readouterr().out
    assert "tertahan 0" in out and "kuota alokasi baru" in out
