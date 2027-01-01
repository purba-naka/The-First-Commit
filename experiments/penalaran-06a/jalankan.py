"""06A. python experiments/penalaran-06a/jalankan.py DATA [--kirim | --coba]. DATA berisi dunia asal dan hasilnya, tidak masuk Git."""

from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import sys
import threading
import time
from pathlib import Path

from first_commit.foresee import foresee
from first_commit.models import TokenLimits
from first_commit.pricing import actual_cost_ae, known_prices, max_cost_ae
from first_commit.providers import DeliveryTimeout, NotSent
from first_commit.providers.cosmosin import TEMPLATE_OVERHEAD_TOKENS, CosmosinClient, interpret, request_key
from first_commit.providers.natural import NaturalTransport
from first_commit.settings import load_settings
from first_commit.worlds.natural_types import NaturalObservation

MODEL, SEED, CAP_AE, REPEATS, THREADS = "deepseek-v4.1-flash-1214", 47, 450_000, 3, 4
WAYS = ("biasa", "coretan", "penalaran")
GROUPS = {"rencana": 25, "gabungan": 14, "acak": 20}
PRICE = known_prices()[MODEL]
KEYS = 'berisi tiga kunci: "action", "goal_changes", "memory_note".'
CHECKED = 'berisi empat kunci, berurutan: "check", "action", "goal_changes", "memory_note".'
CHECK_LINE = "- check: teks paling banyak 300 karakter, ditulis paling dulu, berisi pemeriksaanmu sendiri atas pilihan itu.\n- action: objek"


def events(path: Path) -> list[dict]:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        return [json.loads(body) for (body,) in db.execute("SELECT body FROM events ORDER BY seq")]
    finally:
        db.close()


def situations(data: Path) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {name: [] for name in GROUPS}
    for world, last in (("berbagi-1-akhir", 97), ("bersama-1-akhir", 250)):
        rows = [e for e in events(data / world / "w/world.sqlite") if e["day"] <= last]
        seen = {(e["payload"]["agent_id"], e["day"]): e["payload"] for e in rows if e["kind"] == "observation_frozen"}
        turns = {(t["agent_id"], e["day"]): t for e in rows if e["kind"] == "turns_opened" for t in e["payload"]["turns"]}
        for made in (e for e in rows if e["kind"] == "decision_made" and e["payload"]["valid"]):
            p, key = made["payload"], (made["payload"]["agent_id"], made["day"])
            why = {"your_choice": turns[key]["agent_triggers"], "calendar": turns[key]["protocol_triggers"]}
            obs = NaturalObservation.model_validate({**seen[key], "why_now": why})
            body = NaturalTransport(None, PRICE, "undi", p["prompt_version"], SEED).body(obs)
            if hashlib.sha256(body).hexdigest() != p["context"]["body_sha256"]:
                raise SystemExit(f"permintaan {p['decision_id']} tidak bisa disusun ulang persis")
            problem, kind = foresee(obs, p["action"]), p["action"]["kind"]
            if problem is None:
                group = "acak"
            elif kind == "set_plan":
                group = "rencana"
            elif problem.reason == "tidak_menghasilkan":
                group = "gabungan"
            else:
                continue
            found[group].append({"id": f"{world}/{p['decision_id']}", "group": group, "obs": obs, "body": body, "rules": p["prompt_version"]})
    return found


def chosen(data: Path) -> list[dict]:
    pools, rng = situations(data), random.Random(6)
    print("tersedia", {name: len(pool) for name, pool in pools.items()})
    return [case for name, size in GROUPS.items() for case in rng.sample(pools[name], min(size, len(pools[name])))]


def request(case: dict, way: str) -> tuple[bytes, int]:
    payload = json.loads(case["body"])
    if way == "coretan":
        system = payload["messages"][0]["content"]
        if KEYS not in system or "- action: objek" not in system:
            raise SystemExit("prompt tidak dikenal")
        payload["messages"][0]["content"] = system.replace(KEYS, CHECKED).replace("- action: objek", CHECK_LINE, 1)
    if way == "penalaran":
        payload |= {"reasoning_effort": "low", "max_tokens": 4000}
    return json.dumps(payload, ensure_ascii=False).encode(), payload["max_tokens"]


class Book:
    """Biaya terburuk dicatat sebelum dikirim. Yang tidak jelas tetap dihitung penuh."""

    def __init__(self, path: Path):
        self.db, self.lock = sqlite3.connect(path, check_same_thread=False, isolation_level=None), threading.RLock()
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, situation TEXT, way TEXT, repeat INTEGER, reserved INTEGER, cost INTEGER, "
            "outcome TEXT, reason TEXT, seconds REAL, usage TEXT, reply TEXT, sent_at REAL)"
        )

    def ask(self, query: str, args: tuple = ()) -> list[tuple]:
        with self.lock:
            return self.db.execute(query, args).fetchall()

    def spent(self) -> int:
        return self.ask("SELECT COALESCE(SUM(COALESCE(cost, reserved)), 0) FROM calls")[0][0]

    def reserve(self, row: tuple, amount: int) -> bool:
        with self.lock:
            if self.spent() + amount > CAP_AE:
                return False
            self.ask("INSERT INTO calls (id, situation, way, repeat, reserved, sent_at) VALUES (?, ?, ?, ?, ?, ?)", (*row, amount, time.time()))
            return True

    def settle(self, name: str, cost: int | None, *rest) -> None:
        self.ask("UPDATE calls SET cost = ?, outcome = ?, reason = ?, seconds = ?, usage = ?, reply = ? WHERE id = ?", (cost, *rest, name))

    def done(self) -> set[tuple]:
        return set(self.ask("SELECT situation, way, repeat FROM calls WHERE outcome IS NULL OR outcome NOT IN ('rate_limited', 'unavailable')"))


def send(client: CosmosinClient, book: Book, case: dict, way: str, repeat: int) -> str:
    body, most = request(case, way)
    worst = max_cost_ae(PRICE, TokenLimits(max_input_tokens=len(body) + TEMPLATE_OVERHEAD_TOKENS, max_output_tokens=most))
    for attempt in range(4):
        name = f"penalaran-06a/{case['id']}/{way}/{repeat}/{attempt}"
        if book.ask("SELECT 1 FROM calls WHERE id = ?", (name,)):
            continue
        if not book.reserve((name, case["id"], way, repeat), worst):
            return "plafon"
        key, begin = request_key(name), time.monotonic()
        try:
            http = client.request("POST", "/v1/chat/completions", body, {"Idempotency-Key": key, "x-request-id": key})
        except NotSent:
            book.settle(name, 0, "unavailable", "tidak terkirim", 0, None, None)
            time.sleep(5)
            continue
        except DeliveryTimeout:
            book.settle(name, None, "unknown", "waktu habis", time.monotonic() - begin, None, None)
            return "unknown"
        reply = interpret(http)
        cost = actual_cost_ae(PRICE, reply.usage) if reply.usage else None
        text = http.body.decode("utf-8", "replace")
        book.settle(name, cost, reply.outcome, reply.reason, time.monotonic() - begin, reply.usage and reply.usage.model_dump_json(), text)
        if reply.halt:
            return f"berhenti: {reply.halt}"
        if reply.outcome not in ("rate_limited", "unavailable"):
            return reply.outcome
        time.sleep(10 * (attempt + 1))
    return "gagal"


def main() -> None:
    data, mode = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ""
    cases = chosen(data / "masukan")
    jobs = [(case, way, repeat) for case in cases for way in WAYS for repeat in range(REPEATS)]
    random.Random(7).shuffle(jobs)
    print(f"{len(cases)} situasi, {len(jobs)} permintaan")
    if not mode:
        return
    folder = data / "penalaran-06a"
    folder.mkdir(exist_ok=True)
    book, settings = Book(folder / "hasil.sqlite"), load_settings()
    if mode == "--coba":
        jobs = [next(job for job in jobs if job[1] == way) for way in WAYS]
    finished = book.done()
    todo = [job for job in jobs if (job[0]["id"], job[1], job[2]) not in finished]
    stop, lock = threading.Event(), threading.Lock()

    def work() -> None:
        client = CosmosinClient(settings.api_key, deadline=180)
        while not stop.is_set():
            with lock:
                job = todo.pop() if todo else None
            if job is None:
                return
            said = send(client, book, *job)
            if said == "plafon" or said.startswith("berhenti"):
                print(said, flush=True)
                stop.set()

    threads = [threading.Thread(target=work) for _ in range(THREADS)]
    for thread in threads:
        thread.start()
    while any(t.is_alive() for t in threads):
        time.sleep(60 if mode == "--kirim" else 2)
        print(time.strftime("%H:%M:%S"), "sisa", len(todo), "terpakai", book.spent(), flush=True)
    print("selesai", book.spent(), book.ask("SELECT way, outcome, COUNT(*) FROM calls GROUP BY way, outcome"))


if __name__ == "__main__":
    main()
