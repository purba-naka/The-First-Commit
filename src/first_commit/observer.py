from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .models import Event
from .store import RunStore
from .worlds.natural_types import SHARE_ACTION_KINDS, NaturalManifest

HISTORY = "natural_history.json"
WINDOW_DAYS = 30
REPORT = "report.json"
PROCESSED_TEXT = {
    "ya": "diproses",
    "tidak": "tidak diproses",
    "tidak_pasti": "pemrosesan tidak pasti",
    None: "pemrosesan tidak tercatat",
}
TROUBLE = ("rate_limited", "unavailable", "unknown")
STATUS_TEXT = {
    "decided": "menjalankan keputusan baru",
    "following_plan": "menjalankan langkah rencana lama",
    "continuing_plan": "memilih melanjutkan rencananya",
    "resting": "tidur",
    "deferred": "kesempatan tertunda karena jatah energi",
    "interrupted": "gangguan provider, tanpa tindakan",
    "blocked": "permintaan ditutup, tanpa tindakan",
    "invalid": "jawaban tidak sah, tanpa tindakan",
    "idle": "tidak ada tindakan",
}


def origin_label(manifest: NaturalManifest) -> str:
    if manifest.fixture:
        return f"contoh sintetis {manifest.fixture.fixture_id}, bukan perilaku model"
    return f"live, {manifest.config.model_id}"


def _processed(choice: dict[str, Any]) -> str | None:
    context = choice["context"]
    if context is None or context.get("processed"):
        return context and context["processed"]
    return "ya" if choice["outcome"] in ("ok", "invalid", "refused") else None


def _seen_ids(obs: dict[str, Any]) -> list[str]:
    named = [m["mark_id"] for m in obs["marks"]] + [m["message_id"] for m in obs["messages"]]
    named += [g["goal_id"] for g in obs["goals"]] + [n["note_id"] for n in obs["notes"]]
    named += [f["event_id"] for f in obs["facts"]] + [r["request_id"] for r in obs.get("requests") or []]
    return [*named, obs["plan"]["plan_id"]] if obs["plan"] else named


def history(
    manifest: NaturalManifest, events: Iterable[Event], standing: dict[str, dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    turns: dict[str, dict[str, Any]] = {}
    made: dict[str, Event] = {}
    acted: dict[str, Event] = {}
    bills: dict[str, dict[str, Any]] = {}
    changes: dict[str, list[dict[str, Any]]] = {}
    rows = []
    for e in events:
        p = e.payload
        if e.kind == "day_opened":
            seen, turns, made, acted, bills, changes = {}, {}, {}, {}, {}, {}
        elif e.kind == "observation_frozen":
            seen[p["agent_id"]] = {**p, "event_id": e.event_id}
        elif e.kind == "turns_opened":
            turns = {t["agent_id"]: t for t in p["turns"]}
        elif e.kind == "decision_made":
            made[p["agent_id"]] = e
        elif e.kind == "attempt_recorded":
            bills[p["owner_id"]] = p
        elif e.kind in ("goal_changed", "note_changed"):
            name = p.get("goal_id") or p["note_id"]
            changes.setdefault(p["agent_id"], []).append(
                {
                    "id": name,
                    "op": p["op"],
                    "revision": p["version"]["revision"],
                    "decision_id": p["version"]["origin_decision_id"],
                    "sources": p["version"]["sources"],
                    "event_id": e.event_id,
                }
            )
        elif e.kind == "action_done":
            acted[p["agent_id"]] = e
        elif e.kind == "agent_day":
            rows.append(
                _row(manifest, e, seen.get(p["agent_id"]), turns[p["agent_id"]], made.get(p["agent_id"]),
                     acted.get(p["agent_id"]), changes.get(p["agent_id"], []), bills.get(p["agent_id"]), standing)
            )
    return rows


def _row(
    manifest: NaturalManifest,
    e: Event,
    obs: dict[str, Any] | None,
    turn: dict[str, Any],
    made: Event | None,
    act: Event | None,
    changes: list[dict[str, Any]],
    bill: dict[str, Any] | None,
    standing: dict[str, dict[str, Any]] | None,
) -> dict[str, Any]:
    p, choice = e.payload, made.payload if made else None
    context = choice["context"] if choice else None
    delivery = context["delivery"] if context else None
    done, cost = act.payload if act else None, None
    if bill:
        ledger_id = f"{manifest.run_id}/{bill['attempt_id']}"
        now = (standing or {}).get(ledger_id)
        cost = {
            "attempt_id": ledger_id,
            "then": {k: bill[k] for k in ("billing_status", "reserved_ae", "cost_ae")},
            "now": now or "tidak diketahui",
        }
    return {
        "run_id": manifest.run_id,
        "world_id": manifest.world_id,
        "event_id": e.event_id,
        "cause_id": e.cause_id,
        **p,
        "day": e.day,
        **({"energy_seen_ae": obs and obs["energy_ae"]} if "energy_end_ae" in p else {}),
        "agent_triggers": turn["agent_triggers"],
        "protocol_triggers": turn["protocol_triggers"],
        "waiting_since": turn["waiting_since"],
        "not_scheduled": turn["not_scheduled"],
        "exposure": {
            "observation_id": obs and obs["observation_id"],
            "event_id": obs and obs["event_id"],
            "available": [*_seen_ids(obs), *obs["left_out"]] if obs else [],
            "observed": _seen_ids(obs) if obs else [],
            "sent": context["items_loaded"] if delivery == "terkirim" else [],
            "delivery": delivery,
            "processed": choice and _processed(choice),
            "processed_ids": context["items_loaded"] if choice and _processed(choice) == "ya" else [],
            "prompt_version": context and context["prompt_version"],
            "present": [s["id"] for s in obs["present"]] if obs else [],
        },
        "decision": choice
        and {
            "event_id": made.event_id,
            "source": choice["source"],
            "valid": choice["valid"],
            "reason": choice["reason"],
            "model_version": choice["model_version"],
            "body_sha256": context and context["body_sha256"],
        },
        "execution": done
        and {
            "event_id": act.event_id,
            "cause_id": act.cause_id,
            "from_decision": done["decision_id"],
            "plan_id": done["plan_id"],
            "step": done["step"],
            "kind": done["action"]["kind"],
            "status": done["status"],
            "reason": done["reason"],
            "from_place": done["from_place"],
            "changes": {k: v for k, v in done["changes"].items() if v},
        },
        "personal": changes,
        "cost": cost,
    }


def _tried(store: RunStore, rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    found: dict[str, dict[str, int]] = {}
    for row in rows:
        entry = store.journal_entry(row["decision_id"]) if row["request_outcome"] in ("ok", "invalid") else None
        if entry is None or entry[1] is None or entry[1].decision is None:
            continue
        body = entry[1].decision
        try:
            kind = (json.loads(body) if isinstance(body, str) else body)["action"]["kind"]
        except (ValueError, KeyError, TypeError):
            kind = None
        counts = found.setdefault(kind if kind in SHARE_ACTION_KINDS else "tidak terbaca", {"valid": 0, "tried": 0})
        counts["tried"] += 1
        counts["valid"] += bool(row["decision"]["valid"])
    return dict(sorted(found.items()))


def _share(count: int, whole: int) -> dict[str, Any]:
    return {"count": count, "of": whole, "percent": round(100 * count / whole, 1) if whole else None}


def _count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    outcomes = Counter(r["request_outcome"] for r in rows if r["request_outcome"])
    chosen = [r["execution"]["kind"] for r in rows if r["action_source"] == "decision"]
    sent = [r for r in rows if r["exposure"]["delivery"] in ("terkirim", "tidak_pasti")]
    status = Counter(r["execution"]["status"] for r in rows if r["execution"])
    valid = sum(bool(r["decision"] and r["decision"]["valid"]) for r in rows)
    opportunities = sum(r["eligible"] for r in rows)
    return {
        "days": len(rows),
        "opportunities": opportunities,
        "valid_decisions": valid,
        "no_op_choices": _share(chosen.count("no_op"), valid),
        "rest_choices": _share(chosen.count("rest"), valid),
        "sleeping_days": sum(r["day_status"] == "resting" for r in rows),
        "plan_steps": sum(r["action_source"] == "standing_plan" for r in rows),
        **({"continued_steps": continued} if (continued := sum(r["action_source"] == "continued_plan" for r in rows)) else {}),
        "waiting_days": sum(r["waiting_since"] is not None for r in rows),
        "budget_denied": _share(outcomes["budget_denied"], opportunities),
        "provider_trouble": _share(sum(outcomes[name] for name in TROUBLE), opportunities),
        "requests_sent": len(sent),
        "requests_processed": sum(r["exposure"]["processed"] == "ya" for r in sent),
        "refused_or_filtered": _share(sum(r["request_outcome"] in ("refused", "filtered") for r in sent), len(sent)),
        "local_blocks": outcomes["local_block"],
        "invalid_answers": outcomes["invalid"],
        "conflicts": status["conflict"],
        "failed_actions": status["failed"],
        "goal_changes": sum("-g" in c["id"] for r in rows for c in r["personal"]),
        "note_changes": sum("-n" in c["id"] for r in rows for c in r["personal"]),
        "days_with_company": sum(bool(r["exposure"]["present"]) for r in rows),
        "reading": "pilihan dapat dibaca dari keputusan sah" if valid else "tidak cukup bukti untuk menilai pilihan",
    }


def summarize(manifest: NaturalManifest, rows: list[dict[str, Any]]) -> dict[str, Any]:
    names = sorted({r["agent_id"] for r in rows})
    return {
        "world_id": manifest.world_id,
        "run_id": manifest.run_id,
        "source": origin_label(manifest),
        "days_done": max((r["day"] for r in rows), default=0),
        "days_planned": manifest.config.days,
        "window": WINDOW_DAYS if manifest.config.refill else None,
        "audit": manifest.audit,
        "everyone": _count(rows),
        "agents": {name: _count([r for r in rows if r["agent_id"] == name]) for name in names},
    }


def _ratio(found: dict[str, Any]) -> str:
    return f"{found['count']}/{found['of']}" if found["of"] else "N/A"


def render_summary(summary: dict[str, Any]) -> str:
    whole = summary["everyone"]
    span = f"/{summary['days_planned']}" if not summary["window"] else f", angka dari {summary['window']} hari terakhir"
    lines = [
        f"{summary['world_id']} · hari {summary['days_done']}{span} · sumber {summary['source']}",
        f"catatan status {whole['days']} · kesempatan {whole['opportunities']} · keputusan sah {whole['valid_decisions']} · "
        f"langkah rencana {whole['plan_steps']} · hari tidur {whole['sleeping_days']}",
        f"memilih diam {_ratio(whole['no_op_choices'])} dari keputusan sah · tertunda jatah {_ratio(whole['budget_denied'])} "
        f"dari kesempatan · gangguan provider {_ratio(whole['provider_trouble'])}",
        f"terkirim {whole['requests_sent']}, terbukti diproses {whole['requests_processed']} · "
        f"ditolak atau terfilter {_ratio(whole['refused_or_filtered'])} dari yang terkirim · blokir lokal "
        f"{whole['local_blocks']} · jawaban tidak sah {whole['invalid_answers']}",
        f"konflik {whole['conflicts']} · aksi gagal {whole['failed_actions']} · perubahan tujuan {whole['goal_changes']} · "
        f"perubahan catatan {whole['note_changes']}",
        f"sah/dicoba {' · '.join(f'{k} {v["valid"]}/{v["tried"]}' for k, v in summary.get('tried', {}).items()) or 'tidak ada'}",
        f"bacaan     {whole['reading']}",
        "",
        "individu  kesempatan  sah  diam  istirahat  tidur  rencana  tertunda  gangguan  konflik  tujuan  bertemu",
    ]
    for name, a in summary["agents"].items():
        lines.append(
            f"{name:<9} {a['opportunities']:>10}  {a['valid_decisions']:>3}  {a['no_op_choices']['count']:>4}  "
            f"{a['rest_choices']['count']:>9}  {a['sleeping_days']:>5}  {a['plan_steps']:>7}  "
            f"{a['budget_denied']['count']:>8}  {a['provider_trouble']['count']:>8}  {a['conflicts']:>7}  "
            f"{a['goal_changes']:>6}  {a['days_with_company']:>7}"
        )
    pick = summary["audit"]
    lines += ["", f"hari audit pilihan undian: {pick['agent_id']} hari {pick['day']}"]
    return "\n".join(lines)


def _action_text(action: dict[str, Any]) -> str:
    hidden = ("kind", "text", "review_on")
    extra = ", ".join(
        f"{k} {v}" for k, v in action.items() if k not in hidden and v is not None and not isinstance(v, list)
    )
    steps = [s["kind"] for s in action["steps"]] if isinstance(action.get("steps"), list) else []
    return f"{action['kind']}{f' ({extra})' if extra else ''}{f' langkah {chr(32).join(steps)}' if steps else ''}"


def _contacts(events: list[Event], agent_id: str, day: int) -> list[str]:
    offered: dict[str, list[tuple[int, str]]] = {}
    sent: dict[tuple[int, str, str], str] = {}
    acts: dict[tuple[int, str], str] = {}
    for e in events:
        p = e.payload
        if e.kind == "observation_frozen":
            for name in [m["mark_id"] for m in p["marks"]] + [m["message_id"] for m in p["messages"]] + p["left_out"]:
                offered.setdefault(name, []).append((e.day, p["agent_id"]))
        elif e.kind == "decision_made" and p["context"] and p["context"]["delivery"] == "terkirim":
            how = _processed(p)
            sent |= {
                (e.day, p["agent_id"], name): "masuk permintaan" if how == "ya" else f"masuk permintaan, {PROCESSED_TEXT[how]}"
                for name in p["context"]["items_loaded"]
            }
        elif e.kind == "action_done":
            acts[e.day, p["agent_id"]] = p["action"]["kind"]
    lines = []
    for e in events:
        if e.kind not in ("mark_left", "message_sent"):
            continue
        name, author = e.payload.get("mark_id") or e.payload["message_id"], e.payload.get("author") or e.payload["sender"]
        audience = [(d, who) for d, who in offered.get(name, []) if who != author]
        mine = author == agent_id and e.day == day
        for seen_day, who in audience:
            if mine or (who, seen_day) == (agent_id, day):
                loaded = sent.get((seen_day, who, name), "tidak masuk permintaan")
                lines.append(
                    f"kontak      {name} dari {author} hari {e.day} · tersedia bagi {who} hari {seen_day} · {loaded} · "
                    f"tindakan {who} hari itu {acts.get((seen_day, who), 'tidak ada')}"
                )
        if mine and not audience:
            lines.append(f"kontak      {name} belum tersedia bagi siapa pun")
    return lines


def _afterwards(rows: list[dict[str, Any]], row: dict[str, Any]) -> list[str]:
    if not row["execution"]:
        return []
    name, later = row["execution"]["event_id"], (r for r in rows if r["agent_id"] == row["agent_id"] and r["day"] > row["day"])
    found = next((r for r in later if name in r["exposure"]["sent"]), None)
    if found is None:
        return [f"berikutnya  hasil {name} belum masuk permintaan mana pun"]
    kept = [c["id"] for c in found["personal"] if name in c["sources"]]
    cited = f" · dirujuk {', '.join(kept)}" if kept else ""
    return [f"berikutnya  hasil {name} masuk permintaan {found['agent_id']} hari {found['day']}{cited}"]


def render_day(
    manifest: NaturalManifest,
    events: list[Event],
    agent_id: str,
    day: int,
    standing: dict[str, dict[str, Any]] | None = None,
) -> str:
    rows = history(manifest, events, standing)
    row = next((r for r in rows if (r["agent_id"], r["day"]) == (agent_id, day)), None)
    if row is None:
        raise LookupError(f"tidak ada catatan untuk {agent_id} hari {day}")
    seen, unknown = row["exposure"], []
    lines = [f"{agent_id} · hari {day} · {STATUS_TEXT[row['day_status']]}", f"sumber      {origin_label(manifest)}"]
    obs = next(
        (e.payload for e in events if e.kind == "observation_frozen" and e.day == day and e.payload["agent_id"] == agent_id),
        None,
    )
    if obs:
        stock = ", ".join(f"{k} {v}/{obs['capacity'][k]}" for k, v in obs["stock"].items())
        carry = ", ".join(f"{k} {v}" for k, v in obs["carrying"].items())
        lines.append(f"tersedia    lokasi {obs['place_id']} ({stock}) · membawa {carry} · hadir {', '.join(seen['present']) or 'tidak ada'}")
        lines.append(f"            ID {', '.join(seen['available']) or 'tidak ada'}")
    else:
        lines.append(f"tersedia    tidak mengamati, bangun hari {row['wake_day']}")
    if "energy_end_ae" in row:
        seen_energy = f"{row['energy_seen_ae']} Æ" if obs else "tidak mengamati"
        lines.append(
            f"energi      siklus {row['cycle_id']} · periode {row['period']}/30 · "
            f"saat pengamatan {seen_energy} · akhir hari {row['energy_end_ae']} Æ"
        )
    if row["eligible"]:
        why = [f"pilihan sendiri {', '.join(row['agent_triggers'])}"] if row["agent_triggers"] else []
        why += [f"kalender {', '.join(row['protocol_triggers'])}"] if row["protocol_triggers"] else []
        waited = f" · menunggu sejak hari {row['waiting_since']}" if row["waiting_since"] else ""
        lines.append(f"kesempatan  {row['opportunity_id']} · {' · '.join(why)}{waited}")
    else:
        lines.append(f"kesempatan  tidak ada, {row['not_scheduled']} dari keputusan {row['prior_decision_id']}")
    choice = row["decision"]
    if choice:
        made = next(e.payload for e in events if e.event_id == choice["event_id"])
        how = "" if seen["delivery"] in (None, "tidak_dikirim") else f", {PROCESSED_TEXT[seen['processed']]}"
        lines.append(
            f"permintaan  {seen['delivery'] or 'tidak diketahui'}{how} · {seen['prompt_version']} · ID {', '.join(seen['sent']) or 'tidak ada'}"
        )
        reason = f" · alasan {choice['reason']}" if choice["reason"] else ""
        picked = _action_text(made["action"]) if made["action"] else "tidak ada"
        lines.append(f"keputusan   {row['decision_id']} · {choice['source']} · {row['request_outcome']}{reason} · pilihan {picked}")
        if seen["delivery"] != "terkirim":
            unknown.append("apa yang akan dipilih bila permintaan sampai")
        elif seen["processed"] != "ya":
            unknown.append("apa yang akan dipilih bila permintaan diproses")
    done = row["execution"]
    if done:
        reason = f" · {done['reason']}" if done["reason"] else ""
        whose = "keputusan baru" if row["action_source"] == "decision" else f"rencana {done['plan_id']} langkah {done['step'] + 1}"
        lines.append(f"tindakan    {done['kind']} · dari {whose} ({done['from_decision']}) · {done['status']}{reason}")
        effect = ", ".join(f"{k} {json.dumps(v)}" for k, v in done["changes"].items()) or "tidak ada perubahan benda"
        lines.append(f"akibat      {effect}")
    else:
        lines.append("tindakan    tidak ada")
    for c in row["personal"]:
        lines.append(f"pribadi     {c['op']} {c['id']} revisi {c['revision']} oleh {c['decision_id']}")
    if row["cost"]:
        then, now = row["cost"]["then"], row["cost"]["now"]
        paid = "belum pasti" if then["cost_ae"] is None else f"{then['cost_ae']} Æ"
        current = now if isinstance(now, str) else f"{now['final_ae']} Æ final, {now['held_ae']} Æ tertahan"
        lines.append(f"biaya       saat itu {paid} dari reservasi {then['reserved_ae']} Æ · sekarang {current}")
    lines += _contacts(events, agent_id, day)
    lines += _afterwards(rows, row)
    unknown.append("alasan batin di balik pilihan, karena tidak direkam dan urutan waktu bukan bukti motif")
    lines.append(f"belum tahu  {'; '.join(unknown)}")
    return "\n".join(lines)


def natural_report(store: RunStore, standing: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    manifest = store.manifest()
    rows = history(manifest, store.recent(WINDOW_DAYS) if manifest.config.refill else store.events(), standing)
    return {"summary": {**summarize(manifest, rows), "tried": _tried(store, rows)}, "rows": rows}


def write_natural(path: Path, report: dict[str, Any], note: str = "") -> None:
    privacy = "Berisi ID dan status saja. Teks tujuan, catatan dan pesan tetap di database run yang privat."
    body = {"source": report["summary"]["source"], "privacy": privacy, "note": note, "rows": report["rows"]}
    for name, content in ((HISTORY, body), (REPORT, report["summary"])):
        text = json.dumps(content, ensure_ascii=False, indent=1) + "\n"
        (path / name).write_text(text, encoding="utf-8", newline="\n")


def daily_observer(path: Path) -> Any:
    def observe(view: RunStore) -> None:
        write_natural(path, natural_report(view))

    return observe
