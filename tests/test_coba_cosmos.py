"""Batas token untuk model berjendela besar, dan jeda dunia percobaan saat pilot membuka hari."""

import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from first_commit.estimate import fullest_new, fullest_observation
from first_commit.pricing import known_prices
from first_commit.providers.cosmosin import TEMPLATE_OVERHEAD_TOKENS
from first_commit.providers.natural import NaturalTransport
from first_commit.token_cap import LARGEST_REQUEST, Tokens, token_hold, worst_request
from first_commit.worlds.natural_prompt import NEW_PROMPTS, SAVINGS_PROMPTS

DEEPSEEK = known_prices()["deepseek-v4.1-flash-1214"]
spec = importlib.util.spec_from_file_location("jeda", Path(__file__).resolve().parents[1] / "deploy/coba/jeda.py")
jeda = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jeda)


@pytest.mark.parametrize("prompt", SAVINGS_PROMPTS)
def test_no_request_can_be_larger_than_the_assumed_worst(prompt):
    fullest = fullest_new(prompt) if prompt in NEW_PROMPTS else fullest_observation()
    size = len(NaturalTransport(None, DEEPSEEK, "undi", prompt, 47).body(fullest))
    assert size + TEMPLATE_OVERHEAD_TOKENS <= LARGEST_REQUEST


def test_a_huge_window_no_longer_ends_the_world_on_day_one():
    assert DEEPSEEK.tier_max_input_tokens == 1_000_000 and worst_request(DEEPSEEK) == LARGEST_REQUEST + 1000
    assert token_hold(Tokens(20_000, 0), 3_000_000, 10, DEEPSEEK) is None
    assert token_hold(Tokens(3_000_000 - 10 * worst_request(DEEPSEEK) + 1, 0), 3_000_000, 10, DEEPSEEK)


def status(seconds):
    return json.dumps({"next_at": datetime.fromtimestamp(1_000_000 + seconds, UTC).isoformat()})


@pytest.mark.parametrize(
    ("text", "active", "wait"),
    [
        (status(3000), True, False), (status(101), True, False), (status(99), True, True), (status(0), True, True), (status(-600), True, True),
        (status(3000), False, True), (None, True, True), ("{", True, True), ("{}", True, True), ('{"next_at": null}', True, True),
    ],
)
def test_the_pilot_always_goes_first(text, active, wait):
    assert jeda.must_wait(text, active, 1_000_000) is wait


class Machine:
    """Layanan tiruan: mencatat perintah dan mengubah keadaan percobaan."""

    def __init__(self, coba):
        self.coba, self.said = coba, []

    def __call__(self, *args):
        if args == ("is-active", "first-commit"):
            return "active"
        if args == ("is-active", "first-commit-coba"):
            return self.coba
        self.said.append(args)
        if args[1] == "first-commit-coba":
            self.coba = "active" if args[0] == "start" else "inactive"
        return ""


def play(monkeypatch, tmp_path, coba, times, held=False):
    machine, pilot = Machine(coba), tmp_path / "keeper.json"
    steps = iter(times)

    def advance(_=None):
        seconds = next(steps, None)
        if seconds is None:
            (tmp_path / "SELESAI").touch()
        else:
            pilot.write_text(status(seconds), encoding="utf-8")

    advance()
    if held:
        (tmp_path / "jeda").touch()
    monkeypatch.setattr(jeda, "PILOT", pilot)
    monkeypatch.setattr(jeda, "DRILLS", tmp_path)
    monkeypatch.setattr(jeda, "HELD", tmp_path / "jeda")
    monkeypatch.setattr(jeda, "systemctl", machine)
    monkeypatch.setattr(jeda.time, "time", lambda: 1_000_000)
    monkeypatch.setattr(jeda.time, "sleep", advance)
    assert jeda.main() == 0
    return machine


def test_it_stops_before_and_starts_after_each_pilot_day(monkeypatch, tmp_path):
    machine = play(monkeypatch, tmp_path, "active", [3000, 90, 10, -5, 3500, 3000, 80, 3500])
    stop, start = ("stop", "first-commit-coba"), ("start", "first-commit-coba")
    assert machine.said == [stop, start, stop, start, ("disable", "first-commit-coba-jeda")] and machine.coba == "active"


def test_it_never_starts_what_someone_else_stopped(monkeypatch, tmp_path):
    assert play(monkeypatch, tmp_path, "inactive", [3000, 50, 3000]).said == [("disable", "first-commit-coba-jeda")]


def test_it_releases_the_world_when_the_pilot_ends_during_a_pause(monkeypatch, tmp_path):
    machine = play(monkeypatch, tmp_path, "active", [50])
    assert machine.said[:2] == [("stop", "first-commit-coba"), ("start", "first-commit-coba")] and machine.coba == "active"
