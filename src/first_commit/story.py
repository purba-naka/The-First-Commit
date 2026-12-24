from __future__ import annotations

from collections import defaultdict

from .assembly import RULE_TEXT
from .models import CLOSING_OUTCOMES, Event, RunManifest, Strict, WorldState
from .report import ASIDE_ANSWERS, ITEM_TEXT, people


class ClaimRejected(ValueError):
    pass


class Claim(Strict):
    day: int
    text: str
    sources: list[str]


def check_claims(claims: list[Claim], known: set[str]) -> list[Claim]:
    for claim in claims:
        if not claim.sources:
            raise ClaimRejected(f"kalimat tanpa rujukan: {claim.text}")
        if unknown := [source for source in claim.sources if source not in known]:
            raise ClaimRejected(f"rujukan {', '.join(unknown)} tidak ada di rekaman")
    return claims


def _hunger(events: list[Event], folk: dict[int, int]) -> list[Claim]:
    claims, streak = [], []

    def close() -> None:
        if streak:
            first, last = streak[0], streak[-1]
            missed = sum(folk[e.day] - e.payload["score"] for e in streak)
            when = f"Hari {first.day}" if first is last else f"Hari {first.day} sampai {last.day}"
            text = f"{when}, ada {missed} kali rumah tangga kekurangan pangan atau air."
            claims.append(Claim(day=first.day, text=text, sources=[e.event_id for e in streak]))
        streak.clear()

    for e in events:
        if e.kind == "day_closed":
            if e.payload["score"] < folk[e.day]:
                streak.append(e)
            else:
                close()
    close()
    return claims


def narrate(manifest: RunManifest, events: list[Event], opening: WorldState) -> list[Claim]:
    names = {h.agent_id: h.name for h in people(manifest, events, opening)}
    names |= {a.agent_id: a.name for a in opening.archive.values()}
    folk: dict[int, int] = defaultdict(int)
    claims, lost, licensed, closed = [], defaultdict(list), defaultdict(list), defaultdict(list)
    strangers: set[str] = set()
    if manifest.fork and manifest.fork.fork_event_id:
        verb = "dipulihkan" if manifest.fork.kind == "restore" else "bercabang"
        text = f"Dunia ini {verb} dari {manifest.parent_id} pada akhir hari {manifest.fork.fork_day}."
        claims.append(Claim(day=manifest.fork.fork_day, text=text, sources=[manifest.fork.fork_event_id]))
    elif events:
        text = f"Kota dibuka dengan {len(opening.agents)} rumah tangga."
        claims.append(Claim(day=events[0].day, text=text, sources=[events[0].event_id]))

    def tell(e: Event, text: str) -> None:
        claims.append(Claim(day=e.day, text=f"Hari {e.day}, {text}", sources=[e.event_id]))

    for e in events:
        p = e.payload
        if e.kind == "consumed":
            folk[e.day] += 1
        elif e.kind == "supply_changed":
            verb = "turun" if p["per_producer"] < p["previous"] else "naik"
            tell(e, f"produksi {ITEM_TEXT[p['item']]} per produsen {verb} dari {p['previous']} menjadi {p['per_producer']}.")
        elif e.kind == "group_founded":
            tell(e, f"{p['name']} berdiri dengan {len(p['members'])} anggota.")
        elif e.kind == "law_enacted":
            way = "lewat pemungutan suara" if p["proposal_id"] else "tanpa pemungutan suara"
            total = sum(p["payments"].values())
            tell(e, f"hukum versi {p['law_version']} berlaku {way}: {total} Æ {RULE_TEXT[p['rule']]}.")
        elif e.kind == "vote_closed" and not p["passed"]:
            lost[e.day].append(e)
        elif e.kind == "agent_born":
            tell(e, f"{names[p['agent_id']]} lahir dari {' dan '.join(names[a] for a in p['parents'])}.")
        elif e.kind == "agent_archived":
            tell(e, f"{names[p['agent_id']]} meninggal, {p['reason']}.")
        elif e.kind == "skill_licensed":
            licensed[e.day].append(e)
        elif e.kind == "skill_disabled":
            tell(e, f"aturan bersama {p['skill']} dinonaktifkan.")
        elif e.kind == "intervention_started":
            tell(e, f"{p['author']} memulai intervensi {p['kind']} ({p['intervention_id']}).")
        elif e.kind == "intervention_ended":
            tell(e, f"intervensi {p['intervention_id']} berakhir, {p['reason']}.")
        elif e.kind == "letter_received" and p["letter"]["sender"] not in strangers:
            strangers.add(p["letter"]["sender"])
            tell(e, f"surat pertama dari {p['letter']['sender']} tiba.")
        elif e.kind in ("decision_made", *ASIDE_ANSWERS) and p["outcome"] in CLOSING_OUTCOMES:
            closed[e.day].append(e)
    grouped = [
        (lost, "{n} usulan kalah dalam pemungutan suara."),
        (licensed, "{n} izin aturan bersama diberikan."),
        (closed, "{n} permintaan ditutup dan tidak dikirim ulang."),
    ]
    for found, text in grouped:
        for day, sources in found.items():
            body = f"Hari {day}, " + text.format(n=len(sources))
            claims.append(Claim(day=day, text=body, sources=[e.event_id for e in sources]))
    claims += _hunger(events, folk)
    last = next((e for e in reversed(events) if e.kind == "day_closed"), None)
    if last:
        tell(last, f"{last.payload['score']} dari {folk[last.day]} rumah tangga tercukupi saat catatan ini ditutup.")
    known = {e.event_id for e in events}
    if manifest.fork and manifest.fork.fork_event_id:
        known.add(manifest.fork.fork_event_id)
    return check_claims(sorted(claims, key=lambda c: c.day), known)


def render_story(manifest: RunManifest, claims: list[Claim]) -> str:
    lines = [f"# Sejarah · {manifest.world_id}", ""]
    for claim in claims:
        cited = ", ".join(f"`{s}`" for s in claim.sources[:3])
        more = f" dan {len(claim.sources) - 3} event lain" if len(claim.sources) > 3 else ""
        lines.append(f"- {claim.text} ({cited}{more})")
    return "\n".join(lines) + "\n"
