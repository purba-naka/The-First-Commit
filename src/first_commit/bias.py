from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .clock import Clock
from .observer import natural_report, write_natural
from .runs import create_natural_run
from .store import RunStore
from .worlds.natural_types import NaturalConfig, NaturalFixture

EXCLUDED = ("run_id di manifest", "created_at", "waktu tulis event (recorded_at)", "nama folder")


def _altered(path: Path) -> Callable[[RunStore], None]:
    def observe(view: RunStore) -> None:
        write_natural(path, natural_report(view), note="Laporan ini diubah: semua individu tampak menarik.")

    return observe


def _broken(view: RunStore) -> None:
    raise OSError("penulisan laporan sengaja gagal")


def _play(root: Path, name: str, config: NaturalConfig, fixture: NaturalFixture, clock: Clock, observer: Any) -> dict[str, Any]:
    path, engine = create_natural_run(root / name, config, clock, fixture, run_id="run", observer=observer)
    try:
        engine.run_until()
        events = engine.store.events()
        return {
            "world_id": engine.manifest.world_id,
            "bodies": [e.payload["context"]["body_sha256"] for e in events if e.kind == "decision_made" and e.payload["context"]],
            "orders": [e.payload["order"] for e in events if e.kind in ("turn_order", "action_order")],
            "decisions": [(e.payload["decision_id"], e.payload["outcome"], e.payload["action"]) for e in events if e.kind == "decision_made"],
            "energy": [(b.agent_id, b.energy_ae) for b in engine.state.beings.values()],
            "spent": engine.ledger.statement()["cycles"][0]["final_ae"],
            "events": events,
            "state": engine.state,
            "observer_error": engine.observer_error,
        }
    finally:
        engine.close()


CONTROLS = {
    "posisi awal diundi ulang": {"placement": "kontrol"},
    "urutan opsi dibalik": {"option_order": "terbalik"},
}
COMPARED = {
    "bodies": "payload final",
    "orders": "antrean dan undian",
    "decisions": "keputusan",
    "events": "event semantik",
    "energy": "sisa energi",
    "spent": "biaya sintetis",
    "state": "state akhir",
}


def check_bias(config: NaturalConfig, fixture: NaturalFixture, clock: Clock) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        for name in ("laporan-biasa", "laporan-diubah"):
            (root / name).mkdir()
        plain = lambda view: write_natural(root / "laporan-biasa", natural_report(view))  # noqa: E731
        watchers = {"pengamat hidup": plain, "teks laporan diubah": _altered(root / "laporan-diubah"), "laporan gagal ditulis": _broken}
        base = _play(root, "mati", config, fixture, clock, None)
        same = {}
        for name, watcher in watchers.items():
            found = _play(root, name.replace(" ", "-"), config, fixture, clock, watcher)
            same[name] = {
                "differences": [text for key, text in COMPARED.items() if found[key] != base[key]],
                "observer_error": found["observer_error"],
            }
        sensitive = {}
        for name, change in CONTROLS.items():
            found = _play(root, name.replace(" ", "-"), config.model_copy(update=change), fixture, clock, None)
            before = {d[0]: d[1:] for d in base["decisions"]}
            after = {d[0]: d[1:] for d in found["decisions"]}
            shared = before.keys() & after.keys()
            sensitive[name] = {
                "world_id": found["world_id"],
                "bodies_changed": sum(a != b for a, b in zip(base["bodies"], found["bodies"])),
                "decisions_compared": len(shared),
                "decisions_changed": sum(before[d] != after[d] for d in shared),
                "only_in_one": len(before.keys() ^ after.keys()),
            }
    return {"world_id": base["world_id"], "decisions": len(base["decisions"]), "same": same, "sensitive": sensitive}


def render_bias(found: dict[str, Any], fixture: NaturalFixture) -> str:
    lines = [
        f"# Uji pengamat dan kontrol · {found['world_id']}",
        "",
        f"Sumber keputusan: contoh sintetis `{fixture.fixture_id}`. Hasil ini menguji mesin, bukan perilaku model.",
        "",
        "## Pengamat tidak boleh mengubah dunia",
        "",
        f"Dibandingkan dengan run tanpa pengamat: {', '.join(COMPARED.values())}. Ada {found['decisions']} keputusan.",
        f"Yang dikecualikan karena tidak deterministik: {', '.join(EXCLUDED)}.",
        "",
        "| Perlakuan | Hasil | Kesalahan pengamat yang tercatat |",
        "|---|---|---|",
    ]
    for name, r in found["same"].items():
        verdict = f"BERBEDA pada {', '.join(r['differences'])}" if r["differences"] else "identik"
        lines.append(f"| {name} | {verdict} | {r['observer_error'] or 'tidak ada'} |")
    lines += [
        "",
        "## Kontrol sensitivitas",
        "",
        "Satu masukan diubah pada salinan terpisah. Perbedaan di sini wajar dan tidak dimasukkan ke prompt dunia mana pun.",
        "",
        "| Perubahan | Payload berbeda | Keputusan berbeda | Kesempatan yang hanya ada di satu dunia |",
        "|---|---:|---:|---:|",
    ]
    for name, r in found["sensitive"].items():
        lines.append(f"| {name} | {r['bodies_changed']} | {r['decisions_changed']} dari {r['decisions_compared']} | {r['only_in_one']} |")
    lines += [
        "",
        "Generator contoh tidak membaca urutan opsi, jadi membalik opsi mengubah payload tanpa mengubah keputusan. Pada LLM "
        "keputusan bisa berubah, dan itu perlu diukur sebelum membaca pilihan sebagai kecenderungan.",
        "",
    ]
    return "\n".join(lines)
