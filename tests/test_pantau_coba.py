"""Pemantau dunia percobaan harus menampilkan setiap halaman untuk dunia lama dan baru."""

import importlib.util
from pathlib import Path

import pytest

from first_commit.worlds.natural_prompt import BOTH_PROMPT, NEW_PROMPTS, PLAN_PROMPT
from natural_helpers import make_natural

spec = importlib.util.spec_from_file_location("pantau_coba", Path(__file__).resolve().parents[1] / "deploy/coba/pantau.py")
pantau = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pantau)


@pytest.mark.parametrize("prompt", [BOTH_PROMPT, PLAN_PROMPT, *NEW_PROMPTS])
def test_every_page_shows_every_world(tmp_path, monkeypatch, prompt):
    monkeypatch.setattr(pantau, "service_state", lambda: "active")
    engine = make_natural(path=tmp_path / "world.sqlite", generator="demo", days=40, seed=3, prompt=prompt, refill="tabungan", energy_ae=6_000_000)
    engine.run_until()
    places, tools = list(engine.state.places), engine.state.tools
    engine.close()
    view = pantau.View(pantau.World(tmp_path, tmp_path / "tidak-ada.sqlite"), 250)
    view.world.refresh()
    assert view.world.trouble == ""
    for width in (60, 120):
        for page in pantau.PAGES:
            view.page = page
            for view.pick in range(10) if page == "individu" else (0,):
                text = "\n".join("".join(part for part, _ in line) for line in view.frame(width, 60))
                assert "None" not in text and "Hari 40" in text
            if page == "dunia":
                assert all(place in text for place in places)
    feed = " ".join(row["text"] for row in view.world.feed)
    assert ("menggabungkan" in feed) == bool(prompt in NEW_PROMPTS[1:])
    assert not tools or any(view._tools(holder) for holder in {t.holder for t in tools.values()})
