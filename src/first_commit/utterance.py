"""Pesan yang dikirim bersama tindakan, sejak natural-17. Pesan yang salah ditolak sendiri, tindakannya tetap berjalan."""

from __future__ import annotations

from typing import Any

from .sanitize import SECRET
from .worlds.natural_types import SPEECH_LIMIT, Message, NaturalObservation, Said


def _problem(target: Any, text: Any, present: set[str]) -> str | None:
    if not isinstance(target, str) or not isinstance(text, str):
        return "bentuk_tidak_sah"
    if target not in present:
        return "penerima_tidak_hadir"
    if not text.strip() or not text.isprintable() or SECRET.search(text):
        return "teks_tidak_sah"
    return "teks_terlalu_panjang" if len(text) > SPEECH_LIMIT else None


def speech_events(obs: NaturalObservation, raw: Any) -> list[tuple[str, dict[str, Any]]]:
    """Yang hadir adalah yang terlihat pagi itu. Pesannya sampai paling cepat besok, seperti say."""
    if raw is None or raw == {}:
        return []
    given = raw if isinstance(raw, dict) else {}
    target, text = given.get("to", given.get("target_id")), given.get("text")
    problem = _problem(target, text, {near.id for near in obs.present})
    safe = target if isinstance(target, str) and target in {near.id for near in obs.present} else "tidak_dikenal"
    said = Said(day=obs.day, to=safe, status="failed" if problem else "done", reason=problem, text=None if problem else text)
    events = [("message_tried", {"agent_id": obs.agent_id, "said": said.model_dump(mode="json")})]
    if problem is None:
        message = Message(message_id=f"ucapan-{obs.agent_id}-d{obs.day:03d}", sender=obs.agent_id, recipient=target, day=obs.day, text=text)
        events.append(("message_sent", message.model_dump(mode="json")))
    return events
