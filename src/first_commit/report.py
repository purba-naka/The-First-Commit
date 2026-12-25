from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any

from .aether import cost_alarms
from .agents import split_triggers
from .costs import at_decision, billing_view, current
from .models import CLOSED_IN_PARENT, ITEMS, Event, Household, RunManifest, WorldState

ASIDE_ANSWERS = ("portrait_written", "civic_answer", "words_spoken", "words_heard", "letter_sent", "letter_read")
ITEM_TEXT = {"food": "pangan", "water": "air"}
REASON_TEXT = {
    "no_offer": "tidak ada penawaran tersisa",
    "price_above_bid": "harga penjual di atas tawaran pembeli",
    "insufficient_credits": "saldo tidak cukup",
    "no_bid": "tidak ada pembeli tersisa",
    "stock_limited": "stok terbatas",
    "order_too_small": "jumlah pesanan terlalu kecil",
    "no_order": "rencana tidak memesan barang ini",
}


def people(manifest: RunManifest, events: list[Event], opening: WorldState | None = None) -> list[Household]:
    born = [e.payload for e in events if e.kind == "agent_born"]
    newcomers = [Household(agent_id=b["agent_id"], name=b["name"], produces=b["produces"]) for b in born]
    if opening is None:
        return [*manifest.scenario.households, *newcomers]
    return [
        *(Household(agent_id=a.agent_id, name=a.name, produces=a.produces) for a in opening.agents.values()),
        *newcomers,
    ]


def _gifts(event: Event) -> list[tuple[str, str, dict[str, int], int]]:
    p = event.payload
    if event.kind == "agent_born":
        return [(g["giver"], p["agent_id"], g["stock"], g["credits"]) for g in p["gifts"]]
    if event.kind == "agent_archived":
        return [(p["agent_id"], s["receiver"], s["stock"], s["credits"]) for s in p["shares"]]
    return []


def _ledger(manifest: RunManifest, events: list[Event], opening: WorldState | None = None) -> list[dict[str, Any]]:
    if opening:
        owned = {agent_id: agent.stock for agent_id, agent in opening.agents.items()}
    else:
        owned = {h.agent_id: manifest.scenario.initial_stock for h in manifest.scenario.households}
    stock = {
        (h.agent_id, item): owned.get(h.agent_id, {}).get(item, 0)
        for h in people(manifest, events, opening)
        for item in ITEMS
    }
    moves: dict[tuple[int, str, str], Counter] = defaultdict(Counter)
    closed_days = []
    for e in events:
        p = e.payload
        if e.kind == "produced":
            moves[e.day, p["agent_id"], p["item"]]["produced"] += p["qty"]
        elif e.kind == "trade_executed":
            moves[e.day, p["seller"], p["item"]]["sold"] += p["qty"]
            moves[e.day, p["buyer"], p["item"]]["bought"] += p["qty"]
        elif e.kind == "consumed":
            for item, qty in p["consumed"].items():
                moves[e.day, p["agent_id"], item]["consumed"] += qty
        elif e.kind == "stock_discarded":
            moves[e.day, p["agent_id"], p["item"]]["discarded"] += p["qty"]
        elif e.kind == "day_closed":
            closed_days.append(e.day)
        for giver, receiver, items, _ in _gifts(e):
            for item, qty in items.items():
                moves[e.day, giver, item]["gifted"] -= qty
                moves[e.day, receiver, item]["gifted"] += qty
    rows = []
    for day in closed_days:
        for agent_id, item in stock:
            m = moves[day, agent_id, item]
            start = stock[agent_id, item]
            end = start + m["produced"] + m["bought"] - m["sold"] - m["consumed"] - m["discarded"]
            end += m["gifted"]
            stock[agent_id, item] = end
            rows.append(
                {
                    "day": day,
                    "agent_id": agent_id,
                    "item": item,
                    "start": start,
                    **{k: m[k] for k in ("produced", "bought", "sold", "consumed", "discarded")},
                    **({"gifted": m["gifted"]} if m["gifted"] else {}),
                    "end": end,
                }
            )
    return rows


def _trigger_sources(observed: list[Event]) -> dict[str, dict[str, int]]:
    counts: dict[str, Counter] = {"agent_triggers": Counter(), "protocol_triggers": Counter()}
    for e in observed:
        for source, names in split_triggers(e.payload["plan"], e.payload["triggers"]).items():
            counts[source].update(names)
    return {source: dict(sorted(found.items())) for source, found in counts.items()}


def build_report(
    manifest: RunManifest,
    events: list[Event],
    opening: WorldState | None = None,
    standing: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    by_kind: dict[str, list[Event]] = defaultdict(list)
    for e in events:
        by_kind[e.kind].append(e)
    households = people(manifest, events, opening)
    names = {h.agent_id: h.name for h in households}
    days = [e.day for e in by_kind["day_closed"]]
    done = set(days)
    ledger = _ledger(manifest, events, opening)

    met = Counter(e.payload["agent_id"] for e in by_kind["consumed"] if e.payload["met"] and e.day in done)
    shortages = [
        {
            "day": e.day,
            "agent_id": e.payload["agent_id"],
            "name": names[e.payload["agent_id"]],
            **s,
            "event_id": e.event_id,
        }
        for e in by_kind["consumed"]
        for s in e.payload["shortages"]
        if e.day in done
    ]
    short_days = sorted({s["day"] for s in shortages})
    recovered = None
    if short_days and days[-1] > short_days[-1]:
        recovered = short_days[-1] + 1

    decisions = [e.payload for e in by_kind["decision_made"]]
    external = [d for d in decisions if d["source"] != "rule" and d["reason"] != CLOSED_IN_PARENT]
    sent = [d for d in external if d["outcome"] not in ("local_block", "budget_denied")]
    known = at_decision(by_kind["attempt_recorded"])
    blocked = sum(d["outcome"] in ("refused", "filtered") for d in sent)
    asked = {(d["actor_id"], int(d["decision_id"][-4:])) for d in external}
    first, reached = opening.day if opening else 0, max((e.day for e in events), default=0)

    totals: dict[tuple[int, str], Counter] = defaultdict(Counter)
    for row in ledger:
        totals[row["day"], row["item"]].update(
            {k: row[k] for k in ("start", "produced", "bought", "sold", "consumed", "discarded", "end")}
        )
    scores = {e.day: e.payload["score"] for e in by_kind["day_closed"]}
    prices = {e.day: e.payload["last_price"] for e in by_kind["prices_published"]}
    trades = Counter(e.day for e in by_kind["trade_executed"])
    if opening:
        credits = Counter({agent_id: agent.credits for agent_id, agent in opening.agents.items()})
    else:
        credits = Counter({h.agent_id: manifest.scenario.initial_credits for h in manifest.scenario.households})
    for giver, receiver, _, amount in [gift for e in events for gift in _gifts(e)]:
        credits[giver] -= amount
        credits[receiver] += amount
    for e in by_kind["trade_executed"]:
        cost = e.payload["qty"] * e.payload["price"]
        credits[e.payload["seller"]] += cost
        credits[e.payload["buyer"]] -= cost
    employers = {e.payload["contract_id"]: e.payload["employer"] for e in by_kind["tender_opened"]}
    for e in by_kind["contract_accepted"]:
        credits[employers[e.payload["contract_id"]]] -= e.payload["price"]
    for e in by_kind["skill_licensed"]:
        credits[e.payload["licensee"]] -= e.payload["fee"]
        credits[e.payload["author"]] += e.payload["fee"]
    for e in by_kind["contract_settled"]:
        credits[e.payload["paid_to"]] += e.payload["amount"]

    score, best = sum(scores.values()), sum(e.day in done for e in by_kind["consumed"])
    lowest = min((met[a] for a in names), default=0)
    return {
        "run": {
            "run_id": manifest.run_id,
            "world_id": manifest.world_id,
            "scenario_id": manifest.scenario.scenario_id,
            "seed": manifest.config.seed,
            "policy": manifest.config.policy,
            "mode": manifest.config.mode,
            "rules_version": manifest.rules_version,
            "days_done": len(days),
            "days_planned": manifest.config.days,
            **({"parent_id": manifest.parent_id, "fork_day": manifest.fork.fork_day} if manifest.fork else {}),
        },
        "summary": {
            "score": score,
            "max_score": best,
            "worst_households": {"days_met": lowest, "agent_ids": [a for a in names if met[a] == lowest]},
            "shortage_count": len(shortages),
            "first_shortage_day": short_days[0] if short_days else None,
            "recovered_on_day": recovered,
            "trades": sum(trades.values()),
            "decisions_by_source": dict(sorted(Counter(d["source"] for d in decisions).items())),
            "decisions_by_outcome": dict(sorted(Counter(d["outcome"] for d in decisions).items())),
            "fallback_decisions": sum(d["applied_action"] == "fallback" for d in decisions),
            "continued_after_failure": sum(d["applied_action"] == "continue_plan" for d in decisions),
            "plans_reused": len(by_kind["plan_reused"]),
            "triggers": _trigger_sources(by_kind["observation_frozen"]),
            "delayed_decisions": sum(d["outcome"] == "budget_denied" for d in decisions),
            "attempts_sent": len(sent),
            "attempts_blocked": blocked,
            "local_blocks": sum(d["outcome"] == "local_block" for d in external),
            "blocked_share": blocked / len(sent) if sent else None,
            "unused_fixtures": [
                f"{f.agent_id} hari {f.day}"
                for f in manifest.fixtures
                if first < f.day <= reached and (f.agent_id, f.day) not in asked
            ],
            "cost_ae": known["final_ae"],
            "held_ae": known["held_ae"],
            "cost_now": current(standing),
            "cost_kind": "uang nyata" if manifest.config.mode == "live" else "sintetis, tanpa uang nyata",
        },
        "daily": [
            {
                "day": day,
                "score": scores[day],
                "trades": trades[day],
                "last_price": prices[day],
                "stock": {item: dict(totals[day, item]) for item in ITEMS},
                "short_agents": sorted({s["agent_id"] for s in shortages if s["day"] == day}),
            }
            for day in days
        ],
        "agents": [
            {
                "agent_id": h.agent_id,
                "name": h.name,
                "produces": h.produces,
                "days_met": met[h.agent_id],
                "short_days": sorted({s["day"] for s in shortages if s["agent_id"] == h.agent_id}),
                "decisions": sum(d["actor_id"] == h.agent_id for d in decisions),
                "fallback_decisions": sum(
                    d["actor_id"] == h.agent_id and d["applied_action"] == "fallback" for d in decisions
                ),
                "credits": credits[h.agent_id],
            }
            for h in households
        ],
        "shortages": shortages,
        "ledger": ledger,
    }


def render_summary(report: dict[str, Any]) -> str:
    run, s = report["run"], report["summary"]
    names = {a["agent_id"]: a["name"] for a in report["agents"]}
    worst = s["worst_households"]
    who = "semua sama" if len(worst["agent_ids"]) == len(names) else ", ".join(names[a] for a in worst["agent_ids"])
    share = "N/A" if s["blocked_share"] is None else f"{s['attempts_blocked']}/{s['attempts_sent']}"
    sources = ", ".join(f"{k} {v}" for k, v in s["decisions_by_source"].items()) or "tidak ada"
    if not s["shortage_count"]:
        recovery = "tidak ada kekurangan"
    elif s["recovered_on_day"]:
        recovery = f"mulai hari {s['first_shortage_day']}, pulih hari {s['recovered_on_day']}"
    else:
        recovery = f"mulai hari {s['first_shortage_day']}, belum pulih"
    lines = [f"cabang dari {run['parent_id']} setelah hari {run['fork_day']}"] if "fork_day" in run else []
    lines += [
        f"{run['scenario_id']} · seed {run['seed']} · kebijakan {run['policy']} · mode {run['mode']}",
        f"hari kebutuhan terpenuhi  {s['score']}/{s['max_score']}",
        f"rumah terburuk            {worst['days_met']}/{run['days_done']} ({who})",
        f"kekurangan                {s['shortage_count']} ({recovery})",
        f"transaksi                 {s['trades']}",
        f"keputusan                 {sources}; rencana lama dipakai {s['plans_reused']} kali",
        f"cadangan                  {s['fallback_decisions']} fallback, "
        f"{s['continued_after_failure']} lanjut rencana lama setelah gagal",
        f"ditolak atau terfilter    {share}; blokir lokal {s['local_blocks']}; ditunda {s['delayed_decisions']}",
        f"biaya                     {s['cost_ae']} Æ final, {s['held_ae']} Æ tertahan ({s['cost_kind']})",
    ]
    now = s["cost_now"]
    if now["final_ae"] is None:
        lines.append(f"biaya terkini             {now['status']}, ledger tidak dibuka")
    elif (now["final_ae"], now["held_ae"]) != (s["cost_ae"], s["held_ae"]):
        lines.append(
            f"biaya terkini             {now['final_ae']} Æ final, {now['held_ae']} Æ tertahan, diperbarui {now['updated_at']}"
        )
    if s["unused_fixtures"]:
        lines.append(f"fixture tidak terpakai    {', '.join(s['unused_fixtures'])}")
    lines += ["", "hari  skor  air: produksi/stok akhir  harga pangan/air  kekurangan"]
    for d in report["daily"]:
        water = d["stock"]["water"]
        price = "/".join(str(d["last_price"][item] or "-") for item in ITEMS)
        short = ", ".join(names[a] for a in d["short_agents"]) or "-"
        lines.append(f"{d['day']:>4}  {d['score']:>4}  {water['produced']:>12}/{water['end']:<11}  {price:>16}  {short}")
    return "\n".join(lines)


def render_statement(statement: dict[str, Any], problems: list[str], invoice_usd: Decimal | None = None) -> str:
    label = "BIAYA NYATA" if statement["kind"] == "live" else "biaya sintetis, bukan uang nyata"
    lines = [f"ledger {statement['kind']} · {label}"]
    for c in statement["cycles"]:
        lines.append(
            f"siklus {c['cycle_id']}  batas {c['cap_ae']} Æ · final {c['final_ae']} · "
            f"tertahan {c['held_ae']} · tersedia {c['available_ae']}"
        )
    if room := statement.get("capacity"):
        lines.append(
            f"kapasitas   kas {room['cash_ae']} Æ · dijanjikan ke dunia {room['promised_ae']} Æ · "
            f"kuota alokasi baru {room['unpromised_ae']} Æ"
        )
        lines += [
            f"pool        {p['pool']:<8} plafon {p['limit_ae']} · sudah dilepas {p['released_ae']} · bisa dipakai sekarang {p['usable_ae']}"
            for p in room["pools"]
        ]
        if room["cash_ae"] > 0 >= room["unpromised_ae"]:
            lines.append("            kas masih ada, tetapi semuanya sudah dijanjikan. Dunia baru ditolak sampai siklus berganti")
    lines += ["", "keputusan    status     reservasi  aktual  selisih  tarif"]
    for a in statement["attempts"]:
        settled = a["actual_ae"] is not None
        actual = a["actual_ae"] if settled else "-"
        gap = a["reserved_ae"] - a["actual_ae"] if settled else "-"
        lines.append(
            f"{a['decision_id']:<12} {a['status']:<10} {a['reserved_ae']:>9}  {actual:>6}  {gap:>7}  {a['pricing_version']}"
        )
    if not statement["attempts"]:
        lines.append("belum ada attempt")
    lines.append("")
    for a in statement["anomalies"]:
        state = f"selesai: {a['resolution']}" if a["resolution"] else "terbuka"
        lines.append(f"anomali {a['anomaly_id']}  {a['kind']} · {a['attempt_id'] or '-'} · {a['detail']} · {state}")
    if statement["kind"] == "live":
        lines += [f"ALARM       {text}" for text in cost_alarms(statement)]
    lines.append(f"pengiriman  {'berhenti, ' + statement['stop_reason'] if statement['stop_reason'] else 'diizinkan'}")
    if invoice_usd is not None:
        final = sum(c["final_ae"] for c in statement["cycles"])
        lines.append(f"faktur      {int(invoice_usd * 1_000_000)} Æ, selisih {int(invoice_usd * 1_000_000) - final} Æ")
    lines.append("audit log   " + ("cocok" if not problems else "TIDAK COCOK: " + "; ".join(problems)))
    return "\n".join(lines)


def find_agent(manifest: RunManifest, text: str) -> str:
    for h in manifest.scenario.households:
        if text.lower() in (h.agent_id, h.name.lower()):
            return h.agent_id
    raise LookupError(f"rumah tangga {text} tidak ada")


def render_case(
    manifest: RunManifest,
    events: list[Event],
    agent_id: str,
    day: int,
    opening: WorldState | None = None,
    standing: dict[str, dict[str, Any]] | None = None,
) -> str:
    names = {h.agent_id: h.name for h in people(manifest, events, opening)}
    today = [e for e in events if e.day == day]
    rows = [r for r in _ledger(manifest, events, opening) if r["day"] == day and r["agent_id"] == agent_id]
    if not rows:
        raise LookupError(f"hari {day} belum selesai")
    obs = next(e for e in today if e.kind == "observation_frozen" and e.payload["agent_id"] == agent_id).payload
    made = next((e.payload for e in today if e.payload.get("actor_id") == agent_id), None)
    lines = [f"{names[agent_id]} ({agent_id}) · hari {day}"]
    for change in obs["announcements"]:
        lines.append(
            f"pengumuman  produksi {ITEM_TEXT[change['item']]} per produsen "
            f"{change['previous']} menjadi {change['per_producer']}"
        )
    if made:
        detail = f", alasan {made['reason']}" if made["reason"] else ""
        attempt = next(
            (
                e.payload
                for e in today
                if e.kind == "attempt_recorded" and e.payload["decision_id"] == made["decision_id"]
            ),
            None,
        )
        lines.append(
            f"keputusan   {made['decision_id']} · sumber {made['source']} · hasil {made['outcome']}{detail} · "
            f"tindakan {made['applied_action']} · pemicu {', '.join(made['triggers'])} · {made['cost_ae']} Æ"
        )
        woken = split_triggers(obs["plan"], obs["triggers"])
        named = [f"{who} {', '.join(woken[key])}" for who, key in (("pilihan warga", "agent_triggers"), ("aturan kota", "protocol_triggers")) if woken[key]]
        lines.append(f"dibangunkan {' · '.join(named)}")
        if made["model_version"]:
            lines.append(f"model       {made['model_version']}")
        if context := made.get("context"):
            loaded = len(context["memories_loaded"])
            sent = loaded if context["delivery"] == "terkirim" else 0
            proof = f", diproses {context['processed']}" if context.get("processed") else ""
            lines.append(
                f"konteks     {context['prompt_version']} · {context['body_bytes']} byte · {context['delivery']}{proof} · memori "
                f"dipilih {len(made.get('memory_ids', []))}, dimuat {loaded}, terkirim {sent} · "
                f"jati diri {'dimuat' if context['identity_loaded'] else 'tidak dimuat'}"
            )
        if attempt:
            cost = "belum pasti" if attempt["cost_ae"] is None else f"{attempt['cost_ae']} Æ"
            lines.append(
                f"energi      {attempt['attempt_id']} · reservasi {attempt['reserved_ae']} Æ · "
                f"biaya {cost} · status {attempt['billing_status']}"
            )
            if standing is not None:
                ledger_id = f"{manifest.run_id}/{attempt['attempt_id']}"
                now = next(r["now"] for r in billing_view(manifest.run_id, today, standing) if r["ledger_id"] == ledger_id)
                if now["status"] != attempt["billing_status"]:
                    lines.append(
                        f"terkini     {now['final_ae']} Æ final, {now['held_ae']} Æ tertahan · status {now['status']} · "
                        f"diperbarui {now['updated_at']}"
                    )
        plan = made["plan"]
    else:
        plan = obs["plan"]
        lines.append("keputusan   tidak ada pemicu, rencana lama dipakai")
    lines.append(f"rencana     {plan['plan_id']} dari {plan['decision_id']} · asal {plan['origin']}")
    for e in today:
        p = e.payload
        if e.kind == "order_settled" and p["agent_id"] == agent_id:
            verb = "jual" if p["side"] == "sell" else "beli"
            why = f" · {REASON_TEXT[p['reason']]}" if p["reason"] else ""
            ids = f" · {', '.join(p['trade_ids'])}" if p["trade_ids"] else ""
            lines.append(
                f"pesanan     {verb} {ITEM_TEXT[p['item']]} {p['filled']}/{p['requested']} pada {p['price']} ₡{ids}{why}"
            )
        elif e.kind == "trade_executed" and agent_id in (p["seller"], p["buyer"]):
            lines.append(
                f"transaksi   {p['trade_id']} · {names[p['seller']]} ke {names[p['buyer']]} · "
                f"{p['qty']} {ITEM_TEXT[p['item']]} × {p['price']} ₡"
            )
    for r in rows:
        lines.append(
            f"stok {ITEM_TEXT[r['item']]:<6} {r['start']} + produksi {r['produced']} + beli {r['bought']} "
            f"− jual {r['sold']} − konsumsi {r['consumed']} − terbuang {r['discarded']} = {r['end']}"
        )
    eaten = next(e for e in today if e.kind == "consumed" and e.payload["agent_id"] == agent_id).payload
    if eaten["met"]:
        lines.append("hasil       kebutuhan terpenuhi")
    for s in eaten["shortages"]:
        lines.append(
            f"hasil       kekurangan {ITEM_TEXT[s['item']]}: {REASON_TEXT[s['reason']]} "
            f"(pesanan {s['order_event_id'] or 'tidak ada'}, rencana {s['plan_id']})"
        )
    return "\n".join(lines)
