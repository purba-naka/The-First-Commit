"""Pemantau dunia percobaan harus menampilkan setiap halaman untuk dunia lama dan baru."""

import importlib.util
from pathlib import Path

import pytest

from first_commit.worlds.natural_land import WIDE_PATHS
from first_commit.worlds.natural_prompt import BOTH_PROMPT, BOX_PROMPT, BUILD_PROMPT, CHECK_PROMPT, FILE_PROMPT, GUIDE_PROMPT, NEW_PROMPTS, ONLY_FILE_PROMPT, PLAN_PROMPT, SHARE_PROMPT, TALK_PROMPT, TIDY_PROMPT, WARN_PROMPT, WIDE_USEFUL_PROMPT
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
                assert all(pantau.size_of(line) == width for line in view.frame(width, 60))
            if page == "dunia":
                assert all(place in text for place in places)
    feed = " ".join(row["text"] for row in view.world.feed)
    assert ("menggabungkan" in feed) == bool(prompt in NEW_PROMPTS[1:])
    assert not tools or any(view._tools(holder) for holder in {t.holder for t in tools.values()})


@pytest.fixture(params=[WIDE_USEFUL_PROMPT, SHARE_PROMPT, BUILD_PROMPT, FILE_PROMPT, ONLY_FILE_PROMPT, TIDY_PROMPT, CHECK_PROMPT, WARN_PROMPT, TALK_PROMPT, BOX_PROMPT, GUIDE_PROMPT])
def wide_world(tmp_path, monkeypatch, request):
    monkeypatch.setattr(pantau, "service_state", lambda: "active")
    engine = make_natural(path=tmp_path / "world.sqlite", generator="demo", days=45, seed=6, prompt=request.param, refill="tabungan", energy_ae=6_000_000)
    states = {}
    while engine.next_event() is not None:
        if engine.state.queue and engine.state.queue[0].phase == 0 or not engine.state.queue:
            states[engine.state.day] = engine.state.model_copy(deep=True)
    engine.close()
    view = pantau.View(pantau.World(tmp_path, tmp_path / "tidak-ada.sqlite"), 250)
    view.world.refresh()
    assert view.world.trouble == ""
    return view, states


def picture(view, width=124, height=44):
    return ["".join(part for part, _ in line) for line in view.frame(width, height)]


def test_the_replayed_days_equal_the_real_ones(wide_world):
    view, states = wide_world
    assert sorted(view.world.days) == list(range(1, 46)) and len(states) >= 45
    for day, now in view.world.days.items():
        real = states[day]
        assert now["stock"] == {name: p.stock for name, p in real.places.items()}
        assert now["waiting"] == {name: p.waiting for name, p in real.places.items()}
        assert now["at"] == {name: b.place_id for name, b in real.beings.items()}
        assert now["bags"] == {name: b.carrying for name, b in real.beings.items()}
        assert now["tools"] == {name: t.model_dump(mode="json") for name, t in real.tools.items()}
        assert now["sites"] == {name: s.model_dump(mode="json") for name, s in real.sites.items()}
        assert now["seen"] == {name: {k: [v.day, v.stock] for k, v in b.places_seen.items()} for name, b in real.beings.items()}


@pytest.mark.parametrize(("state", "held", "shown", "alarm"), [("inactive", True, "dijeda sebentar", False), ("inactive", False, "inactive", True), ("active", False, "berjalan", False)])
def test_a_pause_for_the_pilot_is_not_shown_as_a_failure(tmp_path, monkeypatch, state, held, shown, alarm):
    flag = tmp_path / "jeda"
    if held:
        flag.touch()
    monkeypatch.setattr(pantau, "HELD", flag)
    monkeypatch.setattr(pantau.subprocess, "run", lambda *_, **__: type("Done", (), {"stdout": f" {state} "}))
    world = pantau.World(tmp_path, tmp_path / "x.sqlite")
    world.service, world.closed = pantau.service_state(), 5
    view = pantau.View(world, 250)
    assert shown in "".join(text for text, _ in view._title(120))
    assert any("tidak berjalan" in line for line in world.alerts(250)) == alarm


@pytest.mark.parametrize(
    ("note", "shown", "late", "over"),
    [
        ("selesai: batas token, terpakai 2400496 dari 3000000", "dunia selesai, batas token tercapai", False, True),
        ("menunggu jatah harian, tersedia 2379 dari 3252", "menunggu jatah biaya harian", False, False),
        ("router menolak, dicoba lagi sekitar 19:39 UTC", "penyedia model menolak", False, False),
        ("menunggu hari berikutnya sampai 2026-12-31 19:28 UTC", "segera dibuka", True, False),
        ("hari 44 · kesempatan 8 · permintaan 8 · sah 8 · energi cukup · biaya 1428 Æ", "segera dibuka", True, False),
    ],
)
def test_the_real_reason_is_shown_instead_of_being_late(wide_world, note, shown, late, over):
    view, _ = wide_world
    status = view.world.folder / "keeper.json"
    status.write_text(pantau.json.dumps({"next_at": "2026-01-01T00:00:00+00:00", "note": note}), encoding="utf-8")
    view.world.refresh()
    text = " ".join(picture(view))
    assert shown in text and ("terlambat" in text) == late and ("● selesai" in text) == over


def test_personal_files_are_shown_with_their_owner(wide_world):
    view, states = wide_world
    view.page, last = "individu", states[45]
    for view.pick in range(10):
        page, desk = "\n".join("".join(part for part, _ in line) for line in view._detail(200)), last.beings[view.agent].desk
        assert ("Berkas pribadi" in page) == (desk is not None)
        assert ("KELOLA.md" in page) == bool(desk and desk.guide is not None)
        for title, file in (desk.files if desk else {}).items():
            assert title in page and all(line.text.strip() in page for line in file.lines)


def test_a_daily_report_is_not_an_alarm(wide_world):
    view, _ = wide_world
    status, report = view.world.folder / "keeper.json", "hari 44 · kesempatan 8 · permintaan 8 · sah 8 · energi cukup · biaya 1428 Æ"
    for note, alarm in ((report, False), ("tertahan: saldo habis", True)):
        status.write_text(pantau.json.dumps({"next_at": None, "note": note}), encoding="utf-8")
        view.world.refresh()
        assert any(note in line for line in view.world.alerts(250)) == alarm


def test_the_drawing_has_every_road_in_a_straight_line():
    assert {(frozenset(road[:2]), road[2]) for road in pantau.ROADS} == {(frozenset(road[:2]), road[2]) for road in WIDE_PATHS}
    for a, b, _ in pantau.ROADS:
        (ax, ay), (bx, by) = pantau.SPOTS[a], pantau.SPOTS[b]
        assert (ax == bx) != (ay == by)
        between = {(x, y) for x in range(min(ax, bx), max(ax, bx) + 1) for y in range(min(ay, by), max(ay, by) + 1)}
        assert not (between - {(ax, ay), (bx, by)}) & set(pantau.SPOTS.values())


@pytest.mark.parametrize("size", [(96, 30), (100, 30), (124, 44), (200, 60)])
def test_everyone_is_on_the_map_every_day(wide_world, size):
    view, _ = wide_world
    for day in range(1, 46):
        view.at_day = day
        cells = [(text, style) for line in view.frame(*size) for text, style in line]
        shown = {text for text, style in cells if style.startswith("g") and style[1:].isdigit()}
        hidden = sum(int(text[1:]) for text, style in cells if style == "bold" and text[:1] == "+" and text[1:].isdigit())
        assert len({n for n in shown if n.isdigit()}) + hidden >= 10


def test_playing_walks_through_every_day_and_stops(wide_world):
    view, _ = wide_world
    assert view.key(" ") and view.playing and view.at_day == 1
    now, seen, walked = view.since, [], 0
    for _ in range(2000):
        now += 0.1
        view.tick(now)
        if not view.playing:
            break
        if not seen or seen[-1] != view.shown:
            seen.append(view.shown)
        walked += view.phase is not None
        assert len(picture(view)) == 44
    assert seen == list(range(1, 46)) and walked > 400 and view.at_day is None and view.phase is None


def test_one_memory_hides_what_that_individual_never_saw(wide_world):
    view, _ = wide_world
    view.key("m")
    for pick in range(10):
        view.pick = pick
        name, known = view.agent, view.world.days[45]["seen"][view.agent]
        text = "\n".join(picture(view))
        assert text.count("tak dikenal") == 12 - len(known) and f"mengenal {len(known)} dari 12" in text
        assert all((f"─ {place} ─" in text) == (place in known) for place in pantau.SPOTS), name


def test_the_band_marks_every_choice(wide_world):
    view, _ = wide_world
    view.page = "linimasa"
    rows = picture(view, 124, 60)
    for name in view.world.beings:
        row = next(r for r in rows if r.startswith(f"  {name[1:]} "))
        expected = "".join(pantau.MARKS.get(view.world.did[name].get(d, ("", ""))[0], (" ",))[0] for d in range(1, 46))
        assert row[7:52] == expected


def test_gifts_show_on_the_map_and_in_the_talk_page(wide_world):
    view, _ = wide_world
    gifts = view.world.gifts
    for gift in gifts[:15]:
        view.at_day, view.page = gift["day"], "dunia"
        assert any(f"{g['from'][1:]}→{g['to'][1:]}" in "".join(picture(view)) for g in gifts if g["day"] == gift["day"])
    view.page, view.at_day = "percakapan", None
    assert (f"{len(gifts)} pemberian" in "".join(picture(view))) == bool(gifts)
