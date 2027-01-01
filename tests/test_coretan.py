"""Kontrak natural-15: coretan sebelum memilih. Alasannya di experiments/penalaran-06a/README.md."""

import json
import re

import pytest

from first_commit.live import describe_provider
from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.worlds.natural_prompt import CHECK_PROMPT, TIDY_PROMPT, max_output
from natural_helpers import happened, reply
from test_berkas import add, seen
from test_dunia_luas import NO_OP, OBSERVE, play, request


def checked(day, text, action=OBSERVE, *changes):
    return reply(day, "a01", decision={"check": text, "action": action, "goal_changes": [], "file_changes": list(changes)})


@pytest.mark.parametrize("text", ["tas 4/4, jadi tidak bisa ambil", "x" * 2000, None, 7, ["a"], {"b": 1}])
def test_a_scratch_of_any_shape_never_spoils_the_answer(text):
    engine = play(checked(1, text, OBSERVE, add("satu")), prompt=CHECK_PROMPT, days=2)
    assert happened(engine, "decision_made", 1, "a01")[0]["valid"] and len(seen(engine, 2)["AKU.md"]["lines"]) == 1
    engine.close()


def test_the_scratch_is_not_remembered_or_shown_to_anyone():
    engine = play(checked(1, "rahasia-coretan"), prompt=CHECK_PROMPT, days=3)
    assert "rahasia-coretan" not in json.dumps([e.model_dump(mode="json") for e in engine.store.events()])
    assert all("rahasia-coretan" not in json.dumps(seen(engine, 2, who)) for who in engine.state.beings)
    engine.close()


def test_an_answer_without_a_scratch_is_still_valid():
    engine = play(reply(1, "a01", decision={"action": NO_OP, "goal_changes": []}), prompt=CHECK_PROMPT, days=1)
    assert happened(engine, "decision_made", 1, "a01")[0]["valid"]
    engine.close()


def test_only_the_scratch_is_new_in_the_rules():
    engine, before = play(prompt=CHECK_PROMPT, days=1), play(prompt=TIDY_PROMPT, days=1)
    (system, body), (old, was) = request(engine, 1), request(before, 1)
    engine.close()
    before.close()
    new = [line for line in system.splitlines() if line not in old.splitlines()]
    assert len(new) == 2 and '"check", "action", "goal_changes", "file_changes"' in new[0] and new[1].startswith("- check: ")
    assert system.index("- check: ") < system.index("- action: objek") and body == was
    assert not re.search(r"\b(sebaiknya|harus|usahakan|penting|jangan|tas penuh|hitung)\b", new[1], re.IGNORECASE)


def test_the_world_before_refuses_the_scratch_and_keeps_its_output_limit():
    with pytest.raises(DecisionRefused, match="extra_forbidden"):
        parse_decision(json.dumps({"check": "x", "action": NO_OP, "goal_changes": [], "file_changes": []}), "natural-14")
    assert (max_output(TIDY_PROMPT), max_output(CHECK_PROMPT)) == (700, 1000)
    sampling = [describe_provider("deepseek-v4.1-flash-1214", prompt)["sampling"]["max_tokens"] for prompt in (TIDY_PROMPT, CHECK_PROMPT)]
    assert sampling == [700, 1000]
