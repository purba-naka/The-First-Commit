import http.client
import json
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from fake_cosmosin import KEY, FakeCosmosin, completion
from first_commit.aether import Ledger
from first_commit.keeper import Keeper
from first_commit.live import LiveAccess, LiveNotReady, describe_provider, open_live_gateway, reconcile, verify_price
from first_commit.models import Event, TokenLimits, Usage
from first_commit.pricing import PriceError, actual_cost_ae, known_prices, load_catalog, max_cost_ae, usd_to_ae
from first_commit.providers.cosmosin import CosmosinClient, HttpReply
from first_commit.providers.pupuk import COOL_SECONDS, PupukClient, interpret_pupuk, pupuk_host
from first_commit.replay import replay
from first_commit.runs import open_store
from first_commit.settings import Settings, load_settings
from first_commit.token_cap import Tokens, token_hold, trouble_days, trouble_pause, worst_request
from helpers import FakeClock

LUNA = "cx/gpt-6-luna"
PRICE = known_prices()[LUNA]
WORST = worst_request(PRICE)
SECRET = "pk-rahasia-uji"
URL = "https://router.uji/v1"
QUIET = {"action": {"kind": "no_op"}, "goal_changes": [], "memory_note": None}


def refusal(status, code, **more):
    return {"status": status, "body": {"error": {"code": code, "message": "pesan", **more}}}


class Trial:
    def __init__(self, root):
        self.fake, self.clock, self.said = FakeCosmosin(), FakeClock(), []
        self.fake.answer = lambda _: self.replies.pop(0) if self.replies else self.answer(self.usual)
        self.replies, self.usual, self.count = [], QUIET, 0
        self.runs, self.book, self.changes = root / "runs", root / "private" / "billing.sqlite", {}

    def answer(self, content=QUIET, cost=0.00015000000000000001, **changes):
        found = completion(content=content, cost=cost, model=LUNA, **changes)
        self.count += 1
        found["body"]["id"] = f"resp_{self.count}"
        return found

    def client(self):
        port = self.fake.server.server_port
        return PupukClient(
            SecretStr(SECRET), URL, lambda t: http.client.HTTPConnection("127.0.0.1", port, timeout=t), deadline=5, post_interval=0
        )

    def access(self):
        values = {
            "model": LUNA, "live": True, "cycle_cap_usd": Decimal(8), "run_cap_usd": Decimal(6), "run_cap_calls": 100_000,
            "pupuk_key": SecretStr(SECRET), "pupuk_url": URL, "token_cap": 3_000_000, **self.changes,
        }
        return LiveAccess(Settings(**values), self.client(), self.book)

    def run(self, turns=1):
        keeper = Keeper(self.runs, "coba", 47, 1, self.clock, self.access, log=lambda line: None)
        for _ in range(turns):
            self.clock.elapsed += 61
            note = keeper.turn().note
        return note

    def ledger(self):
        return Ledger(self.book, "live", self.clock)

    def store(self):
        return open_store(self.runs / "coba", self.clock)

    def outcomes(self, day):
        store = self.store()
        try:
            return [(e.payload["outcome"], e.payload["reason"]) for e in store.events() if e.kind == "decision_made" and e.day == day]
        finally:
            store.close()


@pytest.fixture
def trial(tmp_path, monkeypatch):
    monkeypatch.setattr(PupukClient, "_cool_until", 0.0)
    monkeypatch.setattr("first_commit.live._get", lambda client, path: [{"id": LUNA}])
    found = Trial(tmp_path)
    yield found
    found.fake.close()


def test_the_cosmosin_catalog_and_key_stay_as_they_were(tmp_path):
    assert len(load_catalog()) == 30 and LUNA not in load_catalog()
    assert set(known_prices()) - set(load_catalog()) == {LUNA}
    env = tmp_path / "env"
    env.write_text(
        f"FIRST_COMMIT_COSMOSIN_API_KEY={KEY}\nPUPUK_KEY={SECRET}\nPUPUK_URL={URL}\nFIRST_COMMIT_MODEL={LUNA}\n"
        "FIRST_COMMIT_CYCLE_CAP_USD=8\nFIRST_COMMIT_TOKEN_CAP=3000000\nFIRST_COMMIT_LIVE=on\n",
        encoding="utf-8",
    )
    both = load_settings(env)
    assert both.uses_pupuk and both.missing_for_live() == [] and both.api_key.get_secret_value() == KEY
    assert SECRET not in repr(both) and KEY not in repr(both)
    chosen = LiveAccess.from_settings(both).client
    assert isinstance(chosen, PupukClient) and chosen._api_key.get_secret_value() == SECRET
    back = both.model_copy(update={"model": "deepseek-v4.1-flash-1214"})
    old = LiveAccess.from_settings(back).client
    assert type(old) is CosmosinClient and old._api_key.get_secret_value() == KEY and back.missing_for_live() == []


def test_pupuk_needs_its_own_key_address_and_token_cap():
    settings = Settings(model=LUNA, live=True, cycle_cap_usd=1, api_key=SecretStr(KEY))
    assert settings.missing_for_live() == ["PUPUK_KEY", "PUPUK_URL", "FIRST_COMMIT_TOKEN_CAP"]
    with pytest.raises(ValidationError):
        Settings(token_cap=0)


@pytest.mark.parametrize(
    "url", ["http://router.uji/v1", "https://router.uji", "https://u:p@router.uji/v1", "https://router.uji/v1?x=1", "router.uji/v1"]
)
def test_the_key_only_travels_to_a_plain_https_address(url):
    with pytest.raises(ValueError):
        pupuk_host(url)


@pytest.mark.parametrize(
    ("usage", "usd"),
    [
        (Usage(input_tokens=1267, output_tokens=164), "0.00020869999999999998"),
        (Usage(input_tokens=1099, output_tokens=174), "0.00019690000000000002"),
        (Usage(input_tokens=1395, output_tokens=25), "0.000152"),
        (Usage(input_tokens=4182, output_tokens=9), "0.00042270000000000003"),
        (Usage(input_tokens=3, cached_input_tokens=4179, output_tokens=9), "0.00004659"),
        (Usage(input_tokens=900, output_tokens=120), "0.00015000000000000004"),
    ],
)
def test_the_derived_tariff_reproduces_every_observed_bill(usage, usd):
    prompt = usage.input_tokens + usage.cached_input_tokens
    raw = {
        "cost": 0, "prompt_tokens": prompt, "completion_tokens": usage.output_tokens,
        "prompt_tokens_details": {"cached_tokens": usage.cached_input_tokens},
    }
    body = {"id": "r", "model": LUNA, "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": raw}
    reply, pause = interpret_pupuk(HttpReply(200, None, json.dumps(body).replace('"cost": 0', f'"cost": {usd}').encode()))
    assert (reply.outcome, reply.usage, reply.halt, pause) == ("ok", usage, None, 0)
    assert usd_to_ae(reply.reported_usd) == actual_cost_ae(PRICE, usage)


def test_a_quiet_world_runs_replays_and_counts_its_tokens(trial):
    trial.run(3)
    store, ledger = trial.store(), trial.ledger()
    manifest = store.manifest()
    assert (manifest.provider_id, manifest.adapter_version, manifest.config.model_id) == ("pupuk", "pupuk-1", LUNA)
    assert (manifest.rules_version, manifest.prompt_version, store.checkpoint().day) == ("natural-5", "alam-id-8", 3)
    assert ledger.audit() == [] and ledger.stop_reason is None and ledger.tokens("coba") == (30 * 1020, 0)
    replay(store)
    store.close()
    ledger.close()
    headers, body, _ = trial.fake.posts[0]
    assert headers["Authorization"] == f"Bearer {SECRET}" and body["model"] == LUNA and body["max_tokens"] == 700
    assert "reasoning_effort" not in body


def test_the_world_stops_before_a_day_could_pass_the_token_cap(trial):
    trial.changes["token_cap"] = 10 * WORST + 25 * 1020
    assert trial.run(3).startswith("hari 3")
    assert trial.run().startswith("selesai: batas token, terpakai 30600 dari") and len(trial.fake.posts) == 30
    trial.run(3)
    assert len(trial.fake.posts) == 30


def test_a_request_can_never_be_larger_than_the_worst_case():
    assert max_cost_ae(PRICE, TokenLimits(max_input_tokens=12_000, max_output_tokens=700)) == 1550
    with pytest.raises(PriceError):
        max_cost_ae(PRICE, TokenLimits(max_input_tokens=12_001, max_output_tokens=700))
    assert WORST == 13_000 and token_hold(Tokens(0, 0), 10 * WORST, 10, PRICE) is None
    assert token_hold(Tokens(1, 0), 10 * WORST, 10, PRICE)


@pytest.mark.parametrize(
    ("cost", "stop"),
    [(None, "provider biaya_tidak_dilaporkan"), (0.00016, "anomali cost_mismatch"), (0.00005, "anomali cost_mismatch")],
)
def test_a_missing_or_different_bill_stops_everything(cost, stop, trial):
    trial.replies = [trial.answer(cost=cost)]
    trial.run()
    ledger = trial.ledger()
    assert ledger.stop_reason == stop and len(trial.fake.posts) == 1
    ledger.close()
    assert "pengiriman berhenti" in trial.run() and len(trial.fake.posts) == 1


def test_an_answer_without_usage_is_held_and_stops(trial):
    trial.replies = [trial.answer(usage=False)]
    trial.run()
    ledger = trial.ledger()
    assert ledger.stop_reason == "anomali metering_missing" and ledger.tokens("coba") == (0, 1)
    ledger.close()


def test_an_exhausted_quota_costs_nothing_and_does_not_burn_days(trial, monkeypatch):
    trial.run()
    trial.replies = [refusal(429, "grant_limit_reached", retry_after=112_772)]
    trial.run()
    assert len(trial.fake.posts) == 11
    assert trial.outcomes(2)[0] == ("rate_limited", "grant_limit_reached")
    assert set(trial.outcomes(2)[1:]) == {("unavailable", "belum_terkirim")}
    for _ in range(5):
        assert "router menolak, dicoba lagi" in trial.run()
    store, ledger = trial.store(), trial.ledger()
    assert store.checkpoint().day == 2 and len(trial.fake.posts) == 11
    assert ledger.audit() == [] and ledger.pending() == [] and ledger.stop_reason is None and ledger.tokens("coba")[0] == 10 * 1020
    replay(store)
    store.close()
    ledger.close()
    trial.clock.elapsed += 16 * 60
    assert "router menolak" in trial.run()
    monkeypatch.setattr(PupukClient, "_cool_until", 0.0)
    assert trial.run().startswith("hari 3")


def test_a_long_outage_waits_longer_each_time(trial, monkeypatch):
    trial.run()
    for minutes in (15, 30, 60, 120):
        trial.replies = [refusal(429, "upstream_quota_exhausted")]
        monkeypatch.setattr(PupukClient, "_cool_until", 0.0)
        assert trial.run().startswith("hari ")
        monkeypatch.setattr(PupukClient, "_cool_until", 0.0)
        trial.clock.elapsed += (minutes - 3) * 60
        assert "router menolak" in trial.run()
        trial.clock.elapsed += 3 * 60


def test_a_broken_gateway_keeps_the_reservation(trial):
    trial.replies = [{"status": 502, "body": "bad gateway"}]
    trial.run()
    ledger = trial.ledger()
    assert ("unavailable", "http_502") in trial.outcomes(1)
    assert ledger.tokens("coba") == (9 * 1020, 1) and ledger.stop_reason is None and len(ledger.pending()) == 1
    assert reconcile(trial.access(), ledger, ledger.pending()[0]) is None
    ledger.close()
    assert trial.run().startswith("hari 2")


@pytest.mark.parametrize("status", [400, 401, 403])
def test_a_rejected_request_stops_for_the_operator(status, trial):
    trial.replies = [refusal(status, "invalid_request")]
    trial.run()
    ledger = trial.ledger()
    assert ledger.stop_reason == f"provider http_{status}" and len(trial.fake.posts) == 1
    ledger.close()


def test_another_model_in_the_answer_is_never_used(trial):
    wrong = trial.answer()
    wrong["body"]["model"] = "cx/gpt-6.2-sol"
    trial.replies = [wrong]
    trial.run()
    ledger = trial.ledger()
    assert trial.outcomes(1)[0][0] == "unknown" and ledger.stop_reason == "provider model_version_changed"
    ledger.close()


def test_poor_answers_stop_the_world_after_enough_evidence(trial):
    trial.usual = "bukan json"
    assert trial.run(5).startswith("hari 5")
    assert trial.run() == "tertahan: jawaban sah 0 dari 50, di bawah 80%" and len(trial.fake.posts) == 50


def test_unknown_prices_and_foreign_clients_are_refused(trial):
    verify_price(trial.client(), PRICE)
    with pytest.raises(LiveNotReady):
        verify_price(trial.client(), load_catalog()["gpt-6-luna"])
    with pytest.raises(LiveNotReady):
        verify_price(CosmosinClient(None), PRICE)
    with pytest.raises(ValueError):
        trial.client().request("POST", "/v1/chat/completions", b"{}")
    with pytest.raises(LiveNotReady, match="hanya tersedia untuk dunia natural"):
        open_live_gateway(trial.access(), SimpleNamespace(world_kind="laboratory", config=None), trial.clock)
    assert trial.fake.posts == [] and describe_provider(LUNA)["pricing_version"] == PRICE.pricing_version


def test_trouble_counts_only_the_latest_run_of_bad_days():
    def made(day, *outcomes):
        return [
            Event(event_id=f"{day}-{i}", world_id="w", seq=1, day=day, phase="decide", kind="decision_made", payload={"outcome": o})
            for i, o in enumerate(outcomes)
        ]

    bad, good = ("rate_limited", "unavailable"), ("ok", "ok", "unavailable")
    now = FakeClock().utcnow()
    assert trouble_days(made(1, *bad) + made(2, *good) + made(3, *bad) + made(4, *bad)) == 2
    assert trouble_pause(made(1, *good), now, now) == 0 and trouble_pause(made(1, *bad), now, now) == COOL_SECONDS
    assert trouble_pause([e for d in range(1, 30) for e in made(d, *bad)], now, now) == 6 * 3600
