from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from .agents import other_item
from .akasha import token_count
from .market import Trade
from .models import CLOSING_OUTCOMES, Letter, Meaning, Phrase, Request, WorldState
from .rng import SplitMix64
from .sanitize import SECRET

if TYPE_CHECKING:
    from .phases import PhaseContext

TARGET = 6
MAX_TEXT = 80
MAX_INBOX = 4
PHRASES_KEPT = 80
PHRASES_PER_AGENT = 12
PROTOCOL = "teks-1"


class SpeechRejected(ValueError):
    pass


def text_problem(text: str) -> str | None:
    if not text.strip() or len(text) > MAX_TEXT or not text.isprintable():
        return "isi kosong, terlalu panjang atau tidak terbaca"
    return "isi menyerupai rahasia" if SECRET.search(text) else None


def _body(raw: Any, key: str) -> Any:
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        raise SpeechRejected("json_rusak") from None
    if not isinstance(data, dict) or set(data) != {key}:
        raise SpeechRejected("bentuk_salah")
    return data[key]


def parse_words(raw: Any) -> str:
    text = _body(raw, "ucapan")
    if not isinstance(text, str) or text_problem(text):
        raise SpeechRejected("ucapan_tidak_sah")
    return text.strip()


def parse_meaning(raw: Any) -> Meaning | None:
    value = _body(raw, "arti")
    if value is None:
        return None
    try:
        return Meaning.model_validate(value)
    except ValidationError:
        raise SpeechRejected("arti_tidak_sah") from None


def letter_problem(state: WorldState, letter: Letter, day: int) -> str | None:
    if letter.recipient != state.world_id or letter.sender == state.world_id:
        return "alamat tidak cocok"
    if letter.sent_day >= day:
        return "ditulis pada hari yang belum dicapai dunia ini"
    if letter.sequence <= state.letters_from.get(letter.sender, 0):
        return "nomor urut sudah pernah diterima"
    return text_problem(letter.text)


def _ask(
    ctx: PhaseContext, kind: str, agent_id: str, code: str, context: dict[str, Any], details: dict[str, Any]
) -> dict[str, Any] | None:
    voice, day = ctx.cortex.voices, ctx.item.day
    if voice is None:
        return None
    mine = [p for p in ctx.state.phrases if p.origin == "luar" or agent_id in p.known_by][-PHRASES_PER_AGENT:]
    examples = [p.model_dump(mode="json", exclude={"day", "known_by"}) for p in mine]
    context = {**context, "examples": examples, "cost": ctx.config.speech.cost}
    obs = ctx.state.observations[agent_id].model_copy(update={"speech": context})
    decision_id = f"{agent_id}-{code}{day:04d}"
    result = voice.ask(decision_id, obs)
    if result is None:
        return None
    speaking = context["stage"] == "speak"
    outcome, reason, value = result.outcome, result.reason, None
    if outcome == "ok":
        try:
            value = parse_words(result.decision) if speaking else parse_meaning(result.decision)
        except SpeechRejected as error:
            outcome, reason = "invalid", str(error)
    attempt = result.attempt
    if speaking:
        details = {**details, "text": value, "tokens": token_count(value) if value else 0}
    else:
        details = {**details, "meaning": value.model_dump(mode="json") if value else None}
        if outcome in CLOSING_OUTCOMES:
            details["text"] = None
        if "intent" in details:
            details["understood"] = details["meaning"] == details["intent"]
    payload = {
        "decision_id": decision_id,
        "agent_id": agent_id,
        **details,
        "source": result.source,
        "outcome": outcome,
        "reason": reason,
        "cost_ae": attempt.cost_ae or 0 if attempt else 0,
    }
    said = ctx.emit(kind, payload)
    if attempt:
        ctx.emit(
            "attempt_recorded",
            {"owner_id": agent_id, "decision_id": decision_id, "civic": True, **attempt.model_dump(mode="json")},
            cause_id=said,
        )
    return payload


def _converse(ctx: PhaseContext, speaker: str, listener: str, wanted: Meaning) -> None:
    intent = wanted.model_dump(mode="json")
    for retry, (say, hear) in enumerate((("b", "d"), ("bk", "dk"))):
        spoken = _ask(
            ctx,
            "words_spoken",
            speaker,
            say,
            {"stage": "speak", "intent": intent, "retry": bool(retry)},
            {"listener": listener, "intent": intent, "retry": bool(retry)},
        )
        if spoken is None or spoken["text"] is None:
            return
        heard = _ask(
            ctx,
            "words_heard",
            listener,
            hear,
            {"stage": "listen", "text": spoken["text"]},
            {"speaker": speaker, "intent": intent, "text": spoken["text"], "retry": bool(retry)},
        )
        if heard is None or heard["outcome"] != "ok" or heard["understood"]:
            return


def _requests(ctx: PhaseContext) -> None:
    agents, day = ctx.state.agents, ctx.item.day
    rng, busy = SplitMix64.from_seed(ctx.config.seed, f"talk:{day}"), set()
    for agent_id in rng.shuffled(sorted(agents)):
        item = other_item(agents[agent_id].produces)
        missing = TARGET - agents[agent_id].stock[item]
        sellers = [a for a in sorted(agents) if agents[a].produces == item and a not in busy]
        if missing < 1 or not sellers:
            continue
        listener = sellers[rng.next() % len(sellers)]
        busy.add(listener)
        _converse(ctx, agent_id, listener, Meaning(act="minta", item=item, qty=missing))


def _clerk(ctx: PhaseContext) -> str:
    agents = sorted(ctx.state.agents)
    return agents[ctx.item.day // ctx.config.speech.contact_days % len(agents)]


def _news(state: WorldState) -> Meaning:
    stock = {item: sum(a.stock[item] for a in state.agents.values()) for item in ("food", "water")}
    item = min(stock, key=lambda name: (stock[name], name))
    return Meaning(act="kabar", item=item, qty=min(7, max(1, stock[item] // len(state.agents))))


def _write_letter(ctx: PhaseContext) -> None:
    spec, state, day = ctx.config.speech, ctx.state, ctx.item.day
    if day % spec.contact_days or (spec.contact == "penjawab" and not state.letters_from):
        return
    intent = _news(state).model_dump(mode="json")
    sequence = state.letters_sent + 1
    _ask(
        ctx,
        "letter_sent",
        _clerk(ctx),
        "s",
        {"stage": "speak", "intent": intent, "retry": False},
        {
            "message_id": f"{state.world_id}/surat-{sequence:04d}",
            "sequence": sequence,
            "protocol": PROTOCOL,
            "intent": intent,
        },
    )


def _read_letters(ctx: PhaseContext) -> None:
    for index, letter in enumerate(list(ctx.state.inbox)):
        _ask(
            ctx,
            "letter_read",
            _clerk(ctx),
            f"r{index}-",
            {"stage": "listen", "text": letter.text},
            {"message_id": letter.message_id, "text": letter.text},
        )


def receive_letters(ctx: PhaseContext) -> None:
    spec, day = ctx.config.speech, ctx.item.day
    if spec is None or spec.contact == "tutup":
        return
    for index, letter in enumerate(ctx.cortex.journal.letters(day)):
        problem = "lebih dari batas surat per hari" if index >= MAX_INBOX else letter_problem(ctx.state, letter, day)
        if problem:
            ctx.emit("letter_refused", {"message_id": letter.message_id, "reason": problem})
        else:
            ctx.emit("letter_received", {"letter": letter.model_dump(mode="json")})


def talk(ctx: PhaseContext) -> None:
    spec = ctx.config.speech
    if spec is None:
        return
    if ctx.item.day % spec.interval_days == 0:
        _requests(ctx)
    if spec.contact != "tutup":
        _read_letters(ctx)
        _write_letter(ctx)


def fulfil(ctx: PhaseContext) -> list[tuple[Trade, str]]:
    done, agents = [], ctx.state.agents
    for index, r in enumerate(ctx.state.requests, 1):
        item = r.wanted.item
        if r.heard.item != item or r.heard.act != "minta":
            continue
        price = ctx.state.last_price[item] or 1
        seller, buyer = agents[r.seller], agents[r.buyer]
        need = min(r.wanted.qty, TARGET - buyer.stock[item])
        qty = min(r.heard.qty, need, seller.stock[item] - 1, buyer.credits // price)
        if qty > 0:
            trade = Trade(f"p{ctx.item.day:04d}-{index:03d}", item, r.seller, r.buyer, qty, price)
            done.append((trade, r.event_id))
    return done


def _remember(state: WorldState, phrase: Phrase) -> None:
    state.phrases = [*state.phrases, phrase][-PHRASES_KEPT:]


def apply_speech(state: WorldState, p: dict[str, Any], day: int, event_id: str, kind: str) -> None:
    if p.get("outcome") in CLOSING_OUTCOMES:
        state.closed[p["decision_id"]] = p["outcome"]
    if kind == "words_heard":
        state.requests = [r for r in state.requests if r.buyer != p["speaker"]]
        if p["outcome"] != "ok":
            return
        wanted = Meaning.model_validate(p["intent"])
        pair = [p["speaker"], p["agent_id"]]
        _remember(
            state,
            Phrase(day=day, text=p["text"], meaning=wanted, understood=p["understood"], origin="sini", known_by=pair),
        )
        if p["meaning"]:
            heard = Meaning.model_validate(p["meaning"])
            state.requests.append(
                Request(buyer=p["speaker"], seller=p["agent_id"], wanted=wanted, heard=heard, event_id=event_id)
            )
    elif kind == "letter_sent":
        if p["sequence"] != state.letters_sent + 1:
            raise ValueError(f"nomor surat {p['sequence']} tidak berurutan")
        state.letters_sent += 1
    elif kind == "letter_received":
        letter = Letter.model_validate(p["letter"])
        if problem := letter_problem(state, letter, day):
            raise ValueError(f"{letter.message_id} {problem}")
        state.letters_from[letter.sender] = letter.sequence
        state.inbox.append(letter)
    elif kind == "letter_read":
        state.inbox = [letter for letter in state.inbox if letter.message_id != p["message_id"]]
        if p["meaning"]:
            meaning = Meaning.model_validate(p["meaning"])
            _remember(
                state,
                Phrase(day=day, text=p["text"], meaning=meaning, understood=True, origin="luar", known_by=[]),
            )


SPEECH_EVENTS = ("words_spoken", "words_heard", "letter_sent", "letter_received", "letter_refused", "letter_read")
