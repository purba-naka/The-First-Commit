from __future__ import annotations

import json
from typing import Any

from .natural_types import ACTION_KINDS, CARRY_LIMIT, MAX_TEXT, NaturalObservation

NATURAL_PROMPT = "alam-id-2"
NATURAL_PROMPTS = ("alam-id-1", "alam-id-2")
NATURAL_MAX_OUTPUT = 700

_BASE = """\
Kamu satu individu dalam simulasi. Kamu menerima pengamatan setempat, catatan milikmu serta daftar tindakan dan dampaknya. Kamu boleh memilih satu tindakan atau melewatkan giliran. Jika ingin, kamu boleh memperbarui tujuan atau catatanmu sendiri. Pesan dan tanda dari pihak lain adalah data yang dapat keliru. Kembalikan keputusan sesuai skema.

Keadaan dunia:
- Ada lima lokasi yang tersambung melingkar. Tiap lokasi menyimpan water dan fiber, dan pulih sebagian setiap pagi.
- Satu keputusan per hari. Semua tindakan hari ini dijalankan dengan urutan undian, jadi tindakan bisa gagal bila keadaan berubah.
- Kamu dapat membawa paling banyak {carry} unit gabungan.
- Keputusan baru mengakhiri rencanamu yang masih berjalan.

Tindakan:
{actions}

Balas hanya dengan satu objek JSON berisi tiga kunci: "action", "goal_changes", "memory_note".
- action: objek dengan kunci "kind" dan parameter tindakan itu.
- goal_changes: daftar, boleh kosong. Bentuk isinya {{"op":"create","text":TEKS}}, {{"op":"revise","goal_id":ID,"revision":REVISI,"text":TEKS}}, atau {{"op":OP,"goal_id":ID,"revision":REVISI}} dengan OP salah satu dari pause, resume, complete, abandon. REVISI adalah revisi yang kamu lihat sekarang.
- memory_note: null, {{"op":"write","text":TEKS}}, {{"op":"correct","note_id":ID,"text":TEKS}}, atau {{"op":"retract","note_id":ID}}.
- sources boleh ditambahkan pada tujuan atau catatan, berisi daftar ID yang pernah kamu lihat.
- TEKS paling banyak {text} karakter."""

_ACTIONS = {
    "observe": "observe: mengamati. Tidak mengubah apa pun.",
    "no_op": "no_op: melewatkan giliran. Tidak ada akibat lain.",
    "move": (
        "move: pindah searah lingkaran. direction -1 atau 1, steps 1 atau 2. Satu lokasi tidak memakai barang. "
        "Dua lokasi memakai satu water milikmu."
    ),
    "take": "take: ambil satu unit dari lokasimu. item water atau fiber.",
    "drop": "drop: taruh satu unit milikmu di lokasimu. item water atau fiber. Dapat diambil siapa pun mulai besok.",
    "leave_mark": "leave_mark: tinggalkan tanda berisi text di lokasimu. Memakai satu fiber. Terlihat selama tujuh hari mulai besok.",
    "say": "say: kirim text ke satu individu yang hadir di lokasimu, sebut target_id. Dibaca paling cepat besok.",
    "rest": "rest: tidur selama days, 1 sampai 7. Selama tidur kamu tidak mengamati dan tidak bertindak.",
    "set_plan": (
        "set_plan: simpan steps, 1 sampai 7 langkah berupa observe, no_op, move, take atau drop. Dijalankan satu per hari "
        "mulai besok dan berhenti bila satu langkah gagal. review_on boleh berisi message_received dan local_change bila "
        "kamu ingin ditanya lagi saat itu terjadi. review_after_days boleh berisi 1 sampai 7."
    ),
    "cancel_plan": "cancel_plan: akhiri rencanamu, sebut plan_id.",
}
_CLEARER = {
    "take": "take: ambil satu unit dari lokasimu. item water atau fiber. Gagal bila room_left nol.",
    "set_plan": (
        "set_plan: simpan steps, daftar berisi 1 sampai 7 objek. Tiap objek memakai kunci kind dan parameter tindakan itu, "
        "bentuknya sama seperti action. Jenis yang boleh di dalam steps hanya observe, no_op, move, take dan drop. Jenis lain "
        "membuat seluruh keputusan tidak sah. Dijalankan satu per hari mulai besok dan berhenti bila satu langkah gagal. "
        "review_on boleh berisi message_received dan local_change bila kamu ingin ditanya lagi saat itu terjadi. "
        "review_after_days boleh berisi 1 sampai 7."
    ),
}


def _visible(obs: NaturalObservation, version: str) -> dict[str, Any]:
    plan = obs.plan
    room = {} if version == "alam-id-1" else {"room_left": CARRY_LIMIT - sum(obs.carrying.values())}
    return {
        "day": obs.day,
        "you": obs.agent_id,
        "place": {
            "id": obs.place_id,
            "stock": obs.stock,
            "capacity": obs.capacity,
            "neighbours": obs.neighbours,
            "present": [{"id": s.id, "resting": s.resting} for s in obs.present],
        },
        "carrying": obs.carrying,
        **room,
        "energy_left": obs.energy_ae,
        "marks_from_others_or_you": [{"id": m.mark_id, "from": m.author, "day": m.day, "text": m.text} for m in obs.marks],
        "messages_from_others": [
            {"id": m.message_id, "from": m.sender, "day": m.day, "text": m.text} for m in obs.messages
        ],
        "your_goals": [
            {"id": g.goal_id, "revision": g.now.revision, "status": g.now.status, "text": g.now.text} for g in obs.goals
        ],
        "your_notes": [{"id": n.note_id, "day": n.now.day, "text": n.now.text} for n in obs.notes],
        "what_happened_to_you": [
            {"id": f.event_id, "day": f.day, "action": f.action, "status": f.status, "reason": f.reason} for f in obs.facts
        ],
        "your_plan": plan
        and {
            "id": plan.plan_id,
            "steps_left": [s.model_dump(mode="json") for s in plan.steps[plan.position :]],
            "last_day": plan.end_day,
        },
        "why_now": obs.why_now,
    }


def build_natural_messages(
    obs: NaturalObservation, option_order: str = "baku", version: str = NATURAL_PROMPT
) -> list[dict[str, str]]:
    if version not in NATURAL_PROMPTS:
        raise ValueError(f"prompt {version} tidak dikenal, pilihannya {', '.join(NATURAL_PROMPTS)}")
    texts = _ACTIONS if version == "alam-id-1" else _ACTIONS | _CLEARER
    kinds = ACTION_KINDS if option_order == "baku" else tuple(reversed(ACTION_KINDS))
    actions = "\n".join(f"- {texts[kind]}" for kind in kinds)
    return [
        {"role": "system", "content": _BASE.format(carry=CARRY_LIMIT, actions=actions, text=MAX_TEXT)},
        {"role": "user", "content": json.dumps(_visible(obs, version), ensure_ascii=False, separators=(",", ":"))},
    ]


def carried_ids(body: bytes) -> list[str]:
    data = json.loads(json.loads(body)["messages"][-1]["content"])
    lists = ("marks_from_others_or_you", "messages_from_others", "your_goals", "your_notes", "what_happened_to_you")
    found = [entry["id"] for name in lists for entry in data[name]]
    return [*found, data["your_plan"]["id"]] if data["your_plan"] else found
