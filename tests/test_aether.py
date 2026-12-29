import subprocess
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from first_commit.aether import AttemptKey, Denied, DuplicateAttempt, Ledger, LedgerError
from first_commit.models import TokenLimits, Usage
from first_commit.providers.fixture import FIXTURE_LIMITS, FIXTURE_PRICE
from helpers import FakeClock

COST_700 = TokenLimits(max_input_tokens=3000, max_output_tokens=250)
USED_450 = Usage(input_tokens=2900, output_tokens=100)
USED_385 = Usage(input_tokens=650, output_tokens=200)
USED_80 = Usage(input_tokens=800)


def key(name, agent="h01", run="r1", world="w1", pool="life"):
    return AttemptKey(name, f"{name}-k", pool, world, run, f"{world}/{agent}")


def fund(ledger, cap=1000, cycle="c1", days=30, daily=None, max_calls=None):
    ledger.open_cycle(cycle, ledger.clock.utcnow(), days, cap)
    ledger.allocate(cycle, "pool", "life", cap, daily_release_ae=daily)
    ledger.allocate(cycle, "world", "w1", cap)
    ledger.allocate(cycle, "run", "r1", cap, parent="w1", max_calls=max_calls)
    ledger.allocate(cycle, "agent", "w1/h01", cap, parent="w1")


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def path(tmp_path):
    return tmp_path / "private" / "billing.sqlite"


@pytest.fixture
def ledger(path, clock):
    book = Ledger(path, "fixture", clock)
    fund(book)
    yield book
    assert book.audit() == []
    book.close()


def send(ledger, name, limits=FIXTURE_LIMITS, **options):
    amount = ledger.reserve(key(name, **options), FIXTURE_PRICE, limits)
    ledger.mark_sent(name)
    return amount


def test_t02_1_only_one_of_two_requests_fits_and_actual_cost_is_settled(ledger):
    assert send(ledger, "a", COST_700) == 700
    with pytest.raises(Denied, match="saldo_global"):
        ledger.reserve(key("b"), FIXTURE_PRICE, COST_700)
    assert ledger.available() == 300
    assert ledger.settle("a", USED_450, "bill-a") == 450
    assert ledger.available() == 550


def test_t02_1_two_processes_race_for_the_same_balance(ledger, path):
    script = (
        "import sys, time\n"
        "from first_commit.aether import Denied, Ledger\n"
        "from helpers import FakeClock\n"
        "from test_aether import COST_700, FIXTURE_PRICE, key\n"
        "book = Ledger(sys.argv[1], 'fixture', FakeClock())\n"
        "book.register_price(FIXTURE_PRICE)\n"
        "print('siap', flush=True)\n"
        "sys.stdin.readline()\n"
        "try:\n"
        "    print(book.reserve(key(sys.argv[2]), FIXTURE_PRICE, COST_700))\n"
        "except Denied as denied:\n"
        "    print(denied.reason)\n"
    )
    racers = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(path), name],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            cwd=Path(__file__).parent,
        )
        for name in ("a", "b")
    ]
    assert [r.stdout.readline().strip() for r in racers] == ["siap", "siap"]
    for r in racers:
        r.stdin.write("mulai\n")
        r.stdin.flush()
    assert sorted(r.communicate(timeout=30)[0].strip() for r in racers) == ["700", "saldo_global"]
    assert ledger.available() == 300


def test_t02_2_timeout_holds_funds_across_restart_and_settles_once(ledger, path, clock):
    send(ledger, "a")
    ledger.hold("a", "timeout")
    second = Ledger(path, "fixture", clock)
    second.recover("r1")
    assert second.available() == 500
    with pytest.raises(DuplicateAttempt):
        second.reserve(key("a"), FIXTURE_PRICE, FIXTURE_LIMITS)
    with pytest.raises(LedgerError, match="butuh bukti"):
        second.release("a")
    assert second.settle("a", USED_385, "bill-a") == 385
    assert second.settle("a", USED_385, "bill-a") == 385
    assert second.available() == 615
    assert second.stop_reason is None
    second.close()


def test_crash_recovery_depends_on_whether_the_request_left(ledger):
    ledger.reserve(key("belum"), FIXTURE_PRICE, FIXTURE_LIMITS)
    send(ledger, "terkirim")
    ledger.recover("r1")
    assert ledger.attempt("belum")["status"] == "released"
    assert ledger.attempt("terkirim")["status"] == "unknown"
    assert ledger.available() == 500


def test_t02_3_changed_price_stops_new_requests(ledger):
    send(ledger, "a")
    raised = FIXTURE_PRICE.model_copy(update={"output_per_mtok": Decimal("3.20")})
    with pytest.raises(Denied, match="stop_paid"):
        ledger.reserve(key("b"), raised, FIXTURE_LIMITS)
    assert ledger.stop_reason == "anomali price_changed"
    assert ledger.settle("a", USED_385) == 385


def test_t02_3_cost_above_reservation_is_recorded_in_full_and_stops(ledger):
    send(ledger, "a")
    assert ledger.settle("a", Usage(input_tokens=1000, output_tokens=375)) == 700
    assert ledger.available() == 300
    with pytest.raises(Denied, match="stop_paid"):
        ledger.reserve(key("b"), FIXTURE_PRICE, FIXTURE_LIMITS)
    with pytest.raises(LedgerError, match="anomali"):
        ledger.allow_paid()
    ledger.resolve_anomaly(1, "faktur diperiksa")
    ledger.allow_paid()
    with pytest.raises(Denied, match="saldo_global"):
        ledger.reserve(key("b"), FIXTURE_PRICE, FIXTURE_LIMITS)


def test_t02_3_missing_metering_holds_and_stops(ledger):
    send(ledger, "a")
    ledger.hold("a", "respons tanpa usage", anomaly=True)
    assert ledger.available() == 500
    assert ledger.stop_reason == "anomali metering_missing"


def test_t02_4_refusal_releases_only_the_difference_even_when_notified_twice(ledger):
    assert send(ledger, "a") == 500
    assert ledger.available() == 500
    ledger.settle("a", USED_80, "bill-a")
    ledger.settle("a", USED_80, "bill-a")
    assert ledger.available() == 920


def test_conflicting_settlement_keeps_the_first_and_raises_an_anomaly(ledger):
    send(ledger, "a")
    ledger.settle("a", USED_80, "bill-a")
    assert ledger.settle("a", USED_385, "bill-a") == 80
    assert ledger.stop_reason == "anomali settlement_conflict"


def test_bill_after_release_is_still_counted(ledger):
    send(ledger, "a")
    ledger.release("a", "provider menyatakan tidak ditagih")
    assert ledger.available() == 1000
    ledger.settle("a", USED_80, "bill-a")
    assert ledger.available() == 920
    assert ledger.stop_reason == "anomali billed_after_release"


def test_kill_switch_blocks_new_requests_but_not_reconciliation(ledger):
    send(ledger, "berjalan")
    ledger.reserve(key("antre"), FIXTURE_PRICE, FIXTURE_LIMITS)
    ledger.stop_paid("operator")
    with pytest.raises(Denied, match="stop_paid"):
        ledger.mark_sent("antre")
    with pytest.raises(Denied, match="stop_paid"):
        ledger.reserve(key("baru"), FIXTURE_PRICE, FIXTURE_LIMITS)
    ledger.settle("berjalan", USED_80)
    assert ledger.available() == 920
    ledger.allow_paid()
    assert send(ledger, "lagi") == 500


def test_new_cycle_neither_inherits_balance_nor_drops_old_debt(ledger, clock):
    send(ledger, "lama")
    ledger.hold("lama", "timeout")
    clock.elapsed += timedelta(days=30).total_seconds()
    assert ledger.available() == 0
    with pytest.raises(Denied, match="tidak_ada_siklus"):
        ledger.reserve(key("celah"), FIXTURE_PRICE, FIXTURE_LIMITS)
    fund(ledger, cap=600, cycle="c2")
    assert ledger.available() == 600
    ledger.settle("lama", USED_385)
    assert ledger.available() == 600
    first, second = ledger.statement()["cycles"]
    assert (first["final_ae"], first["held_ae"], first["available_ae"]) == (385, 0, 615)
    assert second["final_ae"] == 0


def test_daily_release_follows_real_time_only(path, clock):
    book = Ledger(path, "fixture", clock)
    fund(book, cap=6000, daily=500)
    send(book, "a")
    with pytest.raises(Denied, match="saldo_pool"):
        book.reserve(key("b"), FIXTURE_PRICE, FIXTURE_LIMITS)
    clock.elapsed += timedelta(days=1).total_seconds()
    assert send(book, "b") == 500
    assert book.available("pool", "life") == 0
    book.close()


def savings_cycle(book, cycle, cap=30_002):
    book.open_cycle(cycle, book.clock.utcnow(), 30, cap)
    book.allocate(cycle, "pool", "life", cap)
    book.allocate(cycle, "world", "w1", cap)
    book.allocate(cycle, "run", "r1", cap, parent="w1")
    book.allocate_savings(cycle, "w1", ("h01", "h02"), cap)


def test_savings_are_funded_before_equal_daily_shares(path, clock):
    book = Ledger(path, "fixture", clock)
    savings_cycle(book, "c1")
    assert book.available("agent", "w1/h01") == 500
    with pytest.raises(Denied, match="saldo_agent"):
        send(book, "too_soon", COST_700)
    clock.elapsed += 86_399
    assert book.available("agent", "w1/h01") == 500
    clock.elapsed += 1
    send(book, "spent", COST_700)
    book.settle("spent", USED_450, "bill")
    assert book.available("agent", "w1/h01") == 550
    clock.elapsed += 28 * 86_400
    assert book.available("agent", "w1/h01") == 15_001 - 450
    clock.elapsed += 86_400
    savings_cycle(book, "c2")
    snapshot = book.savings("w1")
    assert snapshot["saved"] == {"h01": 14_551, "h02": 15_001}
    assert snapshot["share_ae"] == 225
    assert snapshot["energy"] == {"h01": 14_558, "h02": 15_008}
    assert book.available("agent", "w1/h01") == 14_558
    book.close()
    book = Ledger(path, "fixture", clock)
    savings_cycle(book, "c2")
    assert book.savings("w1") == snapshot
    clock.elapsed += 29 * 86_400
    assert sum(book.savings("w1")["energy"].values()) == 30_002
    clock.elapsed += 86_400
    savings_cycle(book, "c3")
    assert book.savings("w1")["saved"] == {"h01": 14_776, "h02": 15_001}
    assert book.savings("w1")["share_ae"] == 112
    assert book.audit() == []
    book.close()


def test_savings_wait_for_old_bills_and_full_savings_leave_no_new_money(path, clock):
    book = Ledger(path, "fixture", clock)
    savings_cycle(book, "c1")
    clock.elapsed += 86_400
    send(book, "uncertain", COST_700)
    book.hold("uncertain", "timeout")
    clock.elapsed += 30 * 86_400
    with pytest.raises(LedgerError, match="tagihan"):
        savings_cycle(book, "c2")
    assert book.available("agent", "w1/h01") == 0
    book.release("uncertain", "tidak ditagih")
    savings_cycle(book, "c2")
    assert book.savings("w1")["share_ae"] == 0
    assert book.savings("w1")["energy"] == {"h01": 15_001, "h02": 15_001}
    assert book.audit() == []
    book.close()


def test_call_limit_per_run(path, clock):
    book = Ledger(path, "fixture", clock)
    fund(book, cap=6000, max_calls=1)
    send(book, "a")
    with pytest.raises(Denied, match="jumlah_panggilan_run"):
        book.reserve(key("b"), FIXTURE_PRICE, FIXTURE_LIMITS)
    book.close()


def test_every_scope_needs_an_allocation(ledger):
    for options, scope in (({"agent": "h02"}, "agent"), ({"run": "r2"}, "run"), ({"pool": "reserve"}, "pool")):
        with pytest.raises(Denied, match=f"alokasi_{scope}"):
            ledger.reserve(key("x", **options), FIXTURE_PRICE, FIXTURE_LIMITS)


def test_allocations_cannot_exceed_their_parent_or_be_rewritten(ledger):
    with pytest.raises(LedgerError, match="melebihi"):
        ledger.allocate("c1", "pool", "research", 1)
    with pytest.raises(LedgerError, match="melebihi"):
        ledger.allocate("c1", "agent", "w1/h02", 1, parent="w1")
    with pytest.raises(LedgerError, match="sudah ditetapkan"):
        ledger.allocate("c1", "pool", "life", 999)
    with pytest.raises(LedgerError, match="sudah ditetapkan"):
        ledger.open_cycle("c1", ledger.clock.utcnow(), 30, 2000)
    with pytest.raises(LedgerError, match="bertumpuk"):
        ledger.open_cycle("c2", ledger.clock.utcnow(), 30, 1000)


def test_unknown_price_is_denied(ledger):
    vague = FIXTURE_PRICE.model_copy(update={"pricing_version": "kabur", "output_per_mtok": None})
    with pytest.raises(Denied, match="harga_tidak_terukur"):
        ledger.reserve(key("a"), vague, FIXTURE_LIMITS)


def test_fixture_and_live_books_never_mix(ledger, path, clock):
    with pytest.raises(LedgerError, match="fixture"):
        Ledger(path, "live", clock)


def test_audit_detects_a_tampered_balance(path, clock):
    book = Ledger(path, "fixture", clock)
    fund(book)
    send(book, "a")
    book._db.execute("UPDATE reservations SET status = 'released'")
    assert len(book.audit()) == 1
    book.close()
