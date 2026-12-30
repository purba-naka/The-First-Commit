from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from .sanitize import SECRET
from .worlds.natural_types import (
    MAX_TEXT,
    KEEP_PLAN_RULES,
    NATURAL_RULES,
    TEXT_LIMITS,
    Being,
    CorrectNote,
    CreateGoal,
    Decision,
    Goal,
    GoalVersion,
    Note,
    NoteVersion,
    PlanDecision,
    RetractNote,
    ReviseGoal,
    WriteNote,
)

TRANSITIONS = {
    "pause": ("active", "paused"),
    "resume": ("paused", "active"),
    "complete": (None, "completed"),
    "abandon": (None, "abandoned"),
}
OPEN = ("active", "paused")


class DecisionRefused(ValueError):
    pass


def parse_decision(body: Any, rules_version: str = NATURAL_RULES) -> Decision:
    shape = PlanDecision if rules_version in KEEP_PLAN_RULES else Decision
    read = shape.model_validate_json if isinstance(body, str) else shape.model_validate
    try:
        decision = read(body, context=TEXT_LIMITS[rules_version])
    except ValidationError as error:
        raise DecisionRefused(",".join(sorted({e["type"] for e in error.errors()}))) from None
    for text in _texts(decision):
        if not text.strip() or not text.isprintable() or SECRET.search(text):
            raise DecisionRefused("teks_tidak_sah")
    return decision


def text_violations(body: Any, rules_version: str) -> list[dict[str, Any]]:
    limits, found = TEXT_LIMITS[rules_version], []
    try:
        data = json.loads(body) if isinstance(body, str) else body
    except ValueError:
        return found
    if not isinstance(data, dict):
        return found

    def check(path: str, part: Any, limit: int) -> None:
        text = part.get("text") if isinstance(part, dict) else None
        if isinstance(text, str) and len(text) > limit:
            found.append({"field": path, "length": len(text), "limit": limit})

    action = data.get("action")
    if isinstance(action, dict):
        if action.get("kind") == "say":
            check("action.text", action, limits["say"])
        elif action.get("kind") == "leave_mark":
            check("action.text", action, MAX_TEXT)
        elif action.get("kind") == "set_plan" and isinstance(action.get("steps"), list):
            for index, step in enumerate(action["steps"]):
                if isinstance(step, dict) and step.get("kind") == "leave_mark":
                    check(f"action.steps[{index}].text", step, MAX_TEXT)
    if isinstance(data.get("goal_changes"), list):
        for index, change in enumerate(data["goal_changes"]):
            check(f"goal_changes[{index}].text", change, limits["own"])
    check("memory_note.text", data.get("memory_note"), limits["own"])
    return found


def _texts(decision: Decision) -> list[str]:
    parts = [decision.action, *decision.goal_changes, decision.memory_note]
    return [part.text for part in parts if getattr(part, "text", None) is not None]


def _check_sources(being: Being, sources: list[str], shown: list[str]) -> None:
    if set(sources) - set(being.known) - set(shown) - set(being.goals) - set(being.notes):
        raise DecisionRefused("sumber_tidak_terlihat")


def goal_events(
    being: Being, decision: Decision, decision_id: str, day: int, shown: list[str]
) -> list[dict[str, Any]]:
    goals, events = {goal_id: goal.now for goal_id, goal in being.goals.items()}, []
    for change in decision.goal_changes:
        _check_sources(being, change.sources, shown)
        if isinstance(change, CreateGoal):
            goal_id, revision, text, status = f"{being.agent_id}-g{len(goals) + 1:03d}", 1, change.text, "active"
        else:
            goal_id, before = change.goal_id, goals.get(change.goal_id)
            if before is None:
                raise DecisionRefused("tujuan_bukan_milik")
            if before.revision != change.revision:
                raise DecisionRefused("versi_tujuan_basi")
            if before.status not in OPEN:
                raise DecisionRefused("tujuan_sudah_ditutup")
            revision, text, status = before.revision + 1, before.text, before.status
            if isinstance(change, ReviseGoal):
                text = change.text
            else:
                needed, status = TRANSITIONS[change.op]
                if needed and before.status != needed:
                    raise DecisionRefused("peralihan_tujuan_tidak_sah")
        goals[goal_id] = GoalVersion(
            revision=revision, text=text, status=status, day=day, origin_decision_id=decision_id, sources=change.sources
        )
        events.append(
            {
                "agent_id": being.agent_id,
                "goal_id": goal_id,
                "op": change.op,
                "version": goals[goal_id].model_dump(mode="json"),
            }
        )
    return events


def note_event(
    being: Being, decision: Decision, decision_id: str, day: int, shown: list[str]
) -> dict[str, Any] | None:
    change = decision.memory_note
    if change is None:
        return None
    if isinstance(change, WriteNote):
        note_id, revision = f"{being.agent_id}-n{len(being.notes) + 1:03d}", 1
    else:
        note_id, before = change.note_id, being.notes.get(change.note_id)
        if before is None:
            raise DecisionRefused("catatan_bukan_milik")
        if before.now.text is None:
            raise DecisionRefused("catatan_sudah_ditarik")
        revision = before.now.revision + 1
    sources = change.sources if isinstance(change, (WriteNote, CorrectNote)) else []
    _check_sources(being, sources, shown)
    version = NoteVersion(
        revision=revision,
        text=None if isinstance(change, RetractNote) else change.text,
        day=day,
        origin_decision_id=decision_id,
        sources=sources,
    )
    return {"agent_id": being.agent_id, "note_id": note_id, "op": change.op, "version": version.model_dump(mode="json")}


def apply_goal(being: Being, payload: dict[str, Any]) -> None:
    version, goal = GoalVersion.model_validate(payload["version"]), being.goals.get(payload["goal_id"])
    if version.revision != (goal.now.revision + 1 if goal else 1) or (goal and goal.now.status not in OPEN):
        raise ValueError(f"revisi {payload['goal_id']} tidak berurutan")
    if goal is None:
        goal = Goal(goal_id=payload["goal_id"], agent_id=being.agent_id, versions=[])
    being.goals[goal.goal_id] = goal.model_copy(update={"versions": [*goal.versions, version]})


def apply_note(being: Being, payload: dict[str, Any]) -> None:
    version, note = NoteVersion.model_validate(payload["version"]), being.notes.get(payload["note_id"])
    if version.revision != (note.now.revision + 1 if note else 1) or (note and note.now.text is None):
        raise ValueError(f"revisi {payload['note_id']} tidak berurutan")
    if note is None:
        note = Note(note_id=payload["note_id"], agent_id=being.agent_id, versions=[])
    being.notes[note.note_id] = note.model_copy(update={"versions": [*note.versions, version]})


def open_goals(being: Being) -> list[Goal]:
    return [goal for goal in being.goals.values() if goal.now.status in OPEN]


def live_notes(being: Being) -> list[Note]:
    return [note for note in being.notes.values() if note.now.text is not None]
