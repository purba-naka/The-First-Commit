import hashlib
import json
import sys
from pathlib import Path

from first_commit.models import (
    ConsultantSpec,
    Event,
    FixtureResponse,
    GenesisSpec,
    ProviderResult,
    RunConfig,
    RunManifest,
    SenateSpec,
    SpeechSpec,
    SunSpec,
    Usage,
    WorldState,
)
from first_commit.reducer import reduce
from first_commit.store import RunStore
from helpers import make_engine

DATA = Path(__file__).parent / "data"
SEALS = DATA / "lab_seals.json"
SMALL = DATA / "lab_small"
PLAN = {
    "action": "set_plan",
    "sell": {"item": "food", "qty_per_day": 2, "price": 1, "keep": 1},
    "buy": {"item": "water", "qty_per_day": 2, "price": 1},
    "valid_days": 2,
    "review_on": ["trade_failed"],
}


def answers():
    def reply(day, agent_id, outcome="ok", decision=None, usage=Usage(input_tokens=650, output_tokens=200), sent=True):
        return FixtureResponse(day=day, agent_id=agent_id, outcome=outcome, decision=decision, usage=usage, sent=sent)

    return [
        reply(1, "h01", decision=PLAN),
        reply(1, "h02", "refused", {"rahasia": "potongan"}, Usage(input_tokens=800)),
        reply(1, "h03", "invalid", "{rusak"),
        reply(1, "h04", "unavailable"),
        reply(1, "h05", "rate_limited"),
        reply(1, "h06", "filtered", "{potongan"),
        reply(1, "h07", "local_block"),
        reply(1, "h08", "unavailable", sent=False),
        reply(3, "h01", decision={"action": "keep_plan"}),
        reply(5, "h01", decision=PLAN),
    ]


PLANNER = {"strategy": "planned", "fixture_policy": "planner"}
WORLDS = {
    "acuan": {"scenario": "pasar_fajar_ketat", "memory": True},
    "kontrol": {"scenario": "pasar_fajar"},
    "jawaban": {"scenario": "pasar_fajar_ketat", "days": 8, "memory": True, "fixtures": answers()},
    "harian": {"scenario": "pasar_fajar_ketat", "strategy": "daily", "fixture_policy": "planner"},
    "rencana": {"scenario": "pasar_fajar_ketat", "energy_ae": 9_000, **PLANNER},
    "jasa": {
        "scenario": "pasar_fajar_ketat",
        "strategy": "planned",
        "hiring": "trust",
        "consultants": {"h06": ConsultantSpec(ask=3, policy="planner")},
        "energy_ae": 60_000,
    },
    "senat": {"scenario": "pasar_fajar_ketat", "energy_ae": 15_000, "senate": SenateSpec(), **PLANNER},
    "generasi": {
        "scenario": "pasar_fajar_generasi",
        "policy": "instinct",
        "days": 90,
        "energy_ae": 400_000,
        "genesis": GenesisSpec(),
        "portraits": True,
        "memory": True,
        "storytelling": True,
    },
    "bahasa": {
        "scenario": "pasar_fajar_kontak",
        "policy": "idle",
        "days": 40,
        "energy_ae": 80_000,
        "speech": SpeechSpec(cost="mahal"),
    },
    "surya": {
        "scenario": "pasar_fajar_ketahanan",
        "days": 40,
        "sun": SunSpec(daily_ae=90, start_ae=1_000),
        "energy_ae": 60_000,
        **PLANNER,
    },
}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def seal(engine):
    events = engine.store.events()
    return {
        "world_id": engine.manifest.world_id,
        "content_sha256": engine.manifest.content_sha256,
        "events": len(events),
        "events_sha256": digest("".join(e.model_dump_json() + "\n" for e in events)),
        "state_sha256": digest(json.dumps(engine.state.recorded(), ensure_ascii=False)),
        "score": engine.state.score,
        "cost_ae": sum(a["actual_ae"] or 0 for a in engine.ledger.statement()["attempts"]),
    }


def grow(name, path=":memory:"):
    options = {"seed": 42, "days": 30, **WORLDS[name]}
    RunConfig(**{k: v for k, v in options.items() if k not in ("scenario", "fixtures")})
    engine = make_engine(path, **options)
    engine.run_until()
    return engine


def build_small(folder):
    engine = grow("jawaban")
    folder.mkdir(parents=True, exist_ok=True)
    rows = engine.store._db.execute("SELECT decision_id, source, result FROM journal ORDER BY rowid").fetchall()
    journal = [{"decision_id": d, "source": s, "result": json.loads(r) if r else None} for d, s, r in rows]
    files = {
        "manifest.json": json.dumps(json.loads(engine.manifest.model_dump_json()), ensure_ascii=False, indent=1),
        "journal.json": json.dumps(journal, ensure_ascii=False, indent=1),
        "events.jsonl": "\n".join(e.model_dump_json() for e in engine.store.events()),
        "opening.json": engine.store.checkpoint(0).model_dump_json(indent=1),
        "checkpoint.json": engine.store.checkpoint().model_dump_json(indent=1),
    }
    for name, text in files.items():
        (folder / name).write_text(text + "\n", encoding="utf-8", newline="\n")


def load_small(path=":memory:"):
    manifest = RunManifest.model_validate_json((SMALL / "manifest.json").read_text(encoding="utf-8"))
    opening = WorldState.model_validate_json((SMALL / "opening.json").read_text(encoding="utf-8"))
    lines = (SMALL / "events.jsonl").read_text(encoding="utf-8").splitlines()
    store = RunStore(path)
    store.initialize(manifest, opening)
    for row in json.loads((SMALL / "journal.json").read_text(encoding="utf-8")):
        store.journal_open(row["decision_id"], row["source"])
        if row["result"]:
            store.journal_resolve(row["decision_id"], ProviderResult.model_validate_json(json.dumps(row["result"])))
    events, state = [Event.model_validate_json(line) for line in lines], opening
    for day in sorted({e.day for e in events}):
        today = [e for e in events if e.day == day]
        state = reduce(state, today)
        store.append(today, checkpoint=state)
    return store


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    found = {}
    for name in WORLDS:
        engine = grow(name)
        found[name] = seal(engine)
        engine.close()
        print(name, found[name]["events"], found[name]["score"], found[name]["cost_ae"], flush=True)
    SEALS.write_text(json.dumps({"revision": sys.argv[1], "worlds": found}, indent=1) + "\n", encoding="utf-8", newline="\n")
    build_small(SMALL)
