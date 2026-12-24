import hashlib
import json
import threading
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit import cli as cli_module
from first_commit.audit import exposure
from first_commit.cli import main
from first_commit.live import LiveAccess, LiveNotReady
from first_commit.models import RouteGrant, RunConfig
from first_commit.prompts import PromptUnfit, resolve_prompt
from first_commit.providers import NotSent
from first_commit.replay import replay
from first_commit.report import render_case
from first_commit.runs import create_run, open_store, reopen
from first_commit.scenario import load_scenario
from first_commit.service import GatewayHost, RemoteAccess, close_log, open_log, serve
from first_commit.settings import Settings
from helpers import FakeClock

IDENTITY = "Penjaga lumbung yang tenang"


class Bench:
    def __init__(self, root):
        self.root, self.clock, self.server = root, FakeClock(), FakeCosmosin()
        self.server.portrait = completion({"jati_diri": IDENTITY})
        self.runs, self.ledger_path = root / "runs", root / "private" / "billing.sqlite"

    def access(self, calls=100):
        settings = Settings(
            model=MODEL, live=True, cycle_cap_usd=Decimal(1), run_cap_usd=Decimal("0.5"), run_cap_calls=calls,
            api_key=SecretStr(KEY),
        )
        return LiveAccess(settings, self.server.client(), self.ledger_path)

    def create(self, name="run", access=None, agents=("h01",), days=30, **options):
        config = RunConfig(mode="live", model_id=MODEL, api_agents=list(agents), days=days, **options)
        return create_run(
            self.runs, load_scenario("pasar_fajar_ketat"), config, [], self.clock, access or self.access(), name
        )[1]

    def sent(self):
        bodies = [json.loads(json.dumps(body)) for _, body, _ in self.server.posts]
        plans = [b for b in bodies if "jati_diri" not in b["messages"][0]["content"]]
        return [json.loads(b["messages"][1]["content"]) for b in plans]


@pytest.fixture
def bench(tmp_path):
    found = Bench(tmp_path)
    yield found
    found.server.close()


def decisions(engine):
    return [e.payload for e in engine.store.events() if e.kind == "decision_made" and e.payload["source"] == "api"]


@pytest.mark.parametrize(
    ("memory", "portraits", "version"),
    [(False, False, "pasar-id-2"), (True, False, "pasar-id-3"), (False, True, "pasar-id-4"), (True, True, "pasar-id-4")],
)
@pytest.mark.parametrize("separate", [False, True])
def test_what_the_audit_says_is_what_the_body_carries(bench, memory, portraits, version, separate):
    thread = log = access = None
    if separate:
        ready, log = threading.Event(), open_log(bench.root / "gateway.log")
        host = GatewayHost(bench.access(), bench.clock, log)
        door = bench.root / "pintu.json"
        thread = threading.Thread(target=serve, args=(host, door, lambda _: ready.set(), True), daemon=True)
        thread.start()
        assert ready.wait(10)
        access = RemoteAccess(door)
    engine = bench.create(memory=memory, portraits=portraits, access=access)
    engine.run_until()
    assert engine.manifest.prompt_version == version
    made, sent = decisions(engine), bench.sent()
    assert len(made) == len(sent) > 3
    texts = {
        e.payload["memory_id"]: e.payload["text"] for e in engine.store.events() if e.kind == "memory_written"
    }
    loaded = 0
    for payload, data in zip(made, sent):
        context = payload["context"]
        assert (context["prompt_version"], context["delivery"]) == (version, "terkirim")
        assert [texts[m] for m in context["memories_loaded"]] == data.get("memories", [])
        assert context["identity_loaded"] == bool(data.get("who_you_are", {}).get("identity"))
        assert data["day"] == int(payload["decision_id"][-4:])
        loaded += len(context["memories_loaded"])
    assert bool(loaded) == memory
    assert any(d.get("who_you_are", {}).get("identity") == IDENTITY for d in sent) == portraits
    replay(engine.store)
    replayed = [e for e in engine.store.events() if e.kind == "decision_made"]
    assert len(bench.sent()) == len(sent) and replayed
    engine.close()
    if separate:
        access.close()
        thread.join(10)
        close_log(log)


def test_one_final_body_is_priced_hashed_and_sent(bench):
    engine = bench.create(memory=True, portraits=True)
    transport, built = engine.cortex.provider.transport, []
    original = transport.messages
    transport.messages = lambda obs: built.append(obs.day) or original(obs)
    raw = []
    request = transport.client.request

    def capture(method, path, body=None, headers=None):
        if method == "POST":
            raw.append(body)
        return request(method, path, body, headers)

    transport.client.request = capture
    engine.run_until(12)
    made = decisions(engine)
    plans = [b for b in raw if "jati_diri" not in json.loads(b)["messages"][0]["content"]]
    assert len(built) == len(made) == len(plans)
    for payload, body in zip(made, plans):
        assert payload["context"]["body_sha256"] == hashlib.sha256(body).hexdigest()
        assert payload["context"]["body_bytes"] == len(body)
    engine.close()


def test_denied_and_unsent_requests_are_not_counted_as_delivered(bench):
    engine = bench.create(memory=True, access=bench.access(calls=2))
    engine.run_until()
    made = decisions(engine)
    states = [(p["outcome"], p["context"]["delivery"]) for p in made]
    assert states[:2] == [("ok", "terkirim")] * 2
    assert set(states[2:]) == {("budget_denied", "tidak_dikirim")}
    engine.close()
    other = bench.create("gagal", memory=True)

    def unsent(attempt_id, obs):
        raise NotSent

    other.cortex.provider.transport.send = unsent
    other.run_until(1)
    assert decisions(other)[0]["context"]["delivery"] == "tidak_dikirim"
    other.close()


def test_first_decision_has_no_identity_from_the_future(bench):
    bench.server.portrait = completion({"jati_diri": None})
    engine = bench.create(memory=True, portraits=True)
    engine.run_until(3)
    first = bench.sent()[0]
    assert first["memories"] == [] and first["who_you_are"]["identity"] is None
    assert decisions(engine)[0]["context"]["identity_loaded"] is False
    engine.close()
    engine = reopen(bench.runs / "run", bench.clock, bench.access())
    engine.run_until(20)
    for payload, data in zip(decisions(engine), bench.sent()):
        days = [int(m[1:5]) for m in payload["context"]["memories_loaded"]]
        assert all(day <= data["day"] for day in days)
    engine.close()


def test_private_memories_of_others_never_leave(bench):
    engine = bench.create(memory=True, agents=("h01", "h02"))
    engine.run_until()
    notes = [e.payload for e in engine.store.events() if e.kind == "memory_written"]
    private = {n["memory_id"]: n["owner"] for n in notes if n["owner"]}
    assert len(set(private.values())) > 2
    for payload in decisions(engine):
        for memory_id in payload["context"]["memories_loaded"]:
            assert private.get(memory_id, payload["actor_id"]) == payload["actor_id"]
    engine.close()


def test_exposure_separates_found_chosen_loaded_and_sent(bench):
    engine = bench.create(memory=True)
    engine.run_until()
    seen = [exposure(engine.store, p["decision_id"]) for p in decisions(engine)]
    assert any(len(s["found"]) > len(s["selected"]) for s in seen)
    for s in seen:
        assert set(s["selected"]) <= set(s["found"]) and s["loaded"] == s["selected"] == s["sent"]
    late = next(p for p in decisions(engine) if p["context"]["memories_loaded"])
    text = render_case(engine.manifest, engine.store.events(), "h01", int(late["decision_id"][-4:]))
    assert "konteks     pasar-id-3" in text and "dimuat" in text and "terkirim" in text
    engine.close()


def test_impossible_combinations_stop_before_money_or_files(bench):
    assert resolve_prompt(RunConfig(mode="live", memory=True, prompt_version="pasar-id-4")) == "pasar-id-4"
    with pytest.raises(PromptUnfit, match="pasar-id-2 tidak memuat memori"):
        bench.create(memory=True, prompt_version="pasar-id-2")
    with pytest.raises(PromptUnfit, match="pasar-id-3 tidak memuat jati diri"):
        bench.create(portraits=True, prompt_version="pasar-id-3")
    routes = {"routine": f"{MODEL}@pasar-id-1", "crisis": "aturan"}
    with pytest.raises(PromptUnfit, match="rute routine"):
        bench.create(memory=True, strategy="planned", routes=routes)
    grants = {"crisis": RouteGrant(candidate=f"{MODEL}@pasar-id-2", uses=5)}
    with pytest.raises(PromptUnfit, match="hak crisis"):
        bench.create(memory=True, strategy="planned", routes={"routine": "aturan", "crisis": "aturan"}, grants=grants)
    assert not bench.server.posts and not bench.runs.exists() and not bench.ledger_path.exists()


def test_old_live_run_that_ignored_memory_cannot_spend_again(bench):
    engine = bench.create()
    engine.run_until(3)
    store = engine.store
    old = engine.manifest.model_copy(update={"config": engine.manifest.config.model_copy(update={"memory": True})})
    store._set("manifest", old.model_dump_json())
    engine.close()
    sent = len(bench.server.posts)
    with pytest.raises(LiveNotReady, match="pasar-id-2 tidak memuat memori"):
        reopen(bench.runs / "run", bench.clock, bench.access())
    assert len(bench.server.posts) == sent
    store = open_store(bench.runs / "run", bench.clock)
    assert replay(store).to_day == 3
    store.close()


def test_cli_run_with_memory_and_identity_uses_the_fitting_prompt(bench, monkeypatch, capsys):
    monkeypatch.setattr(cli_module, "live_access", lambda: bench.access())
    command = ["run", "--runs-dir", str(bench.runs), "--mode", "live", "--scenario", "pasar_fajar_ketat"]
    assert main([*command, "--memory", "--portraits", "--days", "12"]) == 0
    sent = bench.sent()
    assert any(d["memories"] for d in sent) and any(d["who_you_are"]["identity"] == IDENTITY for d in sent)
    assert "prompt pasar-id-4" in capsys.readouterr().out
