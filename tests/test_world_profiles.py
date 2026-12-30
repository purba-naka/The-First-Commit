import json

import pytest

from first_commit.cli import main
from first_commit.models import PHASES, RunManifest
from first_commit.replay import ReplayMismatch, replay
from first_commit.runs import open_store
from first_commit.worlds import UnsupportedWorld, decode_manifest, rules_for
from first_commit.worlds.natural_types import NATURAL_PHASES, NaturalManifest
from helpers import FakeClock, make_engine
from helpers import reopen as reopen_engine
from lab_seals import SMALL, load_small, seal
from natural_helpers import make_natural, natural_manifest


@pytest.fixture
def cli(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def call(*args, code=0):
        assert main(list(args)) == code
        captured = capsys.readouterr()
        return captured.out if code == 0 else captured.err

    call.runs = tmp_path / "runs"
    return call


def natural_run(cli, *extra):
    return cli("run", "--world", "natural", "--seed", "42", "--days", "6", *extra)


def body_of(manifest):
    return json.loads(manifest.model_dump_json())


def test_recording_without_a_profile_is_read_as_laboratory():
    text = (SMALL / "manifest.json").read_text(encoding="utf-8")
    assert "world_kind" not in json.loads(text)
    manifest = decode_manifest(text)
    assert isinstance(manifest, RunManifest)
    assert (manifest.world_kind, manifest.guidance) == ("laboratory", "experiment")
    store = load_small()
    assert replay(store).events == len(store.events())
    store.close()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"world_kind": "wisata"}, "world_kind wisata tidak dikenal"),
        ({"rules_version": "natural-99"}, "natural memakai aturan natural-99, engine memakai natural-1"),
    ],
)
def test_unknown_profile_or_rules_are_named_and_refused(change, message):
    text = json.dumps(body_of(natural_manifest()) | change)
    with pytest.raises(UnsupportedWorld, match=message):
        rules_for(decode_manifest(text))


def test_replay_refuses_rules_it_does_not_know():
    engine = make_natural(days=2)
    engine.run_until()
    text = json.dumps(body_of(engine.manifest) | {"rules_version": "natural-0"})
    engine.store._db.execute("UPDATE meta SET value = ? WHERE key = 'manifest'", (text,))
    with pytest.raises(ReplayMismatch, match="natural-0"):
        replay(engine.store)
    engine.close()


def test_profiles_do_not_accept_each_others_fields():
    natural = body_of(natural_manifest())
    for field, value in {"initial_goals": ["bangun kota"], "assigned_roles": ["petani"], "universal_reward": 1}.items():
        with pytest.raises(ValueError, match=field):
            NaturalManifest.model_validate_json(json.dumps(natural | {"config": natural["config"] | {field: value}}))
    with pytest.raises(ValueError):
        NaturalManifest.model_validate_json(json.dumps(natural | {"scenario": {}}))
    engine = make_engine(days=2)
    lab = body_of(engine.manifest)
    engine.close()
    with pytest.raises(ValueError):
        RunManifest.model_validate_json(json.dumps(lab | {"world_kind": "natural"}))


def test_natural_starts_without_purpose_and_without_lab_defaults():
    config = natural_manifest().config
    assert (config.initial_goals, config.assigned_roles, config.scripted_events) == ([], [], [])
    assert (config.social_currency, config.universal_reward, config.observer_feedback) == (None, None, False)
    assert config.allow_paid_calls is False
    assert not {"policy", "api_agents", "routes", "genesis", "skills"} & set(type(config).model_fields)


@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (["--world", "natural", "--scenario", "pasar_fajar"], "natural menolak --scenario"),
        (["--world", "natural", "--policy", "baseline"], "natural menolak --policy"),
        (["--world", "natural", "--api-agents", "h01"], "natural menolak --api-agents"),
        (["--world", "natural", "--strategy", "daily"], "natural menolak --strategy"),
        (["--world", "natural", "--memory"], "natural menolak --memory"),
        (["--world", "natural", "--genesis"], "natural menolak --genesis"),
        (["--world", "natural", "--use-routing"], "natural menolak --use-routing"),
        (["--world", "natural", "--skill", "x@1"], "natural menolak --skill"),
        (["--world", "natural", "--guidance", "gentle"], "gentle belum tersedia"),
        (["--world", "natural", "--guidance", "experiment"], "pakai observe"),
        (["--world", "laboratory", "--guidance", "observe"], "pakai experiment"),
        (["--world", "laboratory", "--no-observer"], "hanya untuk dunia natural"),
        (["--prompt", "alam-id-1", "--option-order", "baku"], "--prompt, --option-order hanya untuk dunia natural"),
        (["--world", "wisata"], "tidak dikenal, pilihannya laboratory, natural"),
        (["--world", "natural", "--mode", "live"], "belum siap"),
        (["--world", "natural", "--mode", "live", "--fixtures", "natural_quiet"], "respons contoh"),
        (["--world", "natural", "--fixtures", "tidak_ada"], "tidak ditemukan"),
        (["--world", "natural", "--days", "0"], "days"),
    ],
)
def test_crossed_options_stop_before_anything_exists(cli, tmp_path, monkeypatch, flags, message):
    for name in ("FIRST_COMMIT_LIVE", "FIRST_COMMIT_MODEL", "FIRST_COMMIT_COSMOSIN_API_KEY", "FIRST_COMMIT_ENV_FILE"):
        monkeypatch.delenv(name, raising=False)
    assert message in cli("run", *flags, code=1)
    assert list(tmp_path.iterdir()) == []


def test_old_command_still_means_the_market(cli):
    cli("run", "--days", "3")
    manifest = json.loads(next(cli.runs.glob("*/manifest.json")).read_text(encoding="utf-8"))
    assert manifest["world_kind"] == "laboratory"
    assert manifest["scenario"]["scenario_id"] == "pasar_fajar"
    assert (manifest["config"]["policy"], manifest["config"]["energy_ae"]) == ("baseline", 41_666)


@pytest.mark.parametrize(
    "command",
    [
        ["fork", "--day", "2"],
        ["chronicle", "write"],
        ["laws"],
        ["family"],
        ["stories"],
        ["contracts"],
    ],
)
def test_lab_commands_refuse_natural_without_touching_it(cli, tmp_path, command):
    natural_run(cli)
    before = {p.name for p in cli.runs.iterdir()}
    events = len(open_events(cli))
    assert "belum didukung untuk dunia natural, tidak ada yang diubah" in cli(*command, code=1)
    assert {p.name for p in cli.runs.iterdir()} == before
    assert len(open_events(cli)) == events
    assert {p.name for p in tmp_path.iterdir()} == {"runs"}


def open_events(cli):
    store = open_store(next(cli.runs.glob("*natural*")), FakeClock())
    try:
        return store.events()
    finally:
        store.close()


def test_pair_and_compare_refuse_a_mixed_couple(cli):
    cli("run", "--days", "3")
    natural_run(cli)
    lab, natural = sorted(p.name for p in cli.runs.iterdir())
    if "natural" in lab:
        lab, natural = natural, lab
    for command in (["pair", "--run", lab, "--with", natural], ["compare", "--run", lab, "--with", natural]):
        assert "belum didukung untuk dunia natural" in cli(*command, code=1)
    assert not list(cli.runs.glob("*.sqlite"))


def test_shared_commands_serve_both_worlds(cli, tmp_path):
    for start in (lambda: cli("run", "--days", "6", "--until", "2"), lambda: natural_run(cli, "--until", "2")):
        start()
        name = max(cli.runs.iterdir()).name
        run = ["--run", name]
        assert "hari 3/6" in cli("step-day", *run)
        cli("next-event", *run)
        cli("pause", *run)
        assert "hari 4/6 · dijeda" in cli("run-until", *run, "--day", "5")
        assert "hari 6/6" in cli("resume", *run)
        assert "replay cocok · hari 0 sampai 6" in cli("replay", *run, "--offline")
        assert "Æ" in cli("billing", *run)
    saved = tmp_path / "salinan"
    cli("backup", "--to", str(saved))
    cli("restore-backup", "--from", str(saved), "--runs-dir", str(tmp_path / "pulih"))
    for path in (tmp_path / "pulih").iterdir():
        assert "replay cocok" in cli("replay", "--runs-dir", str(tmp_path / "pulih"), "--run", path.name, "--offline")


def test_worlds_run_side_by_side_without_leaking(tmp_path):
    def lab():
        return make_engine(seed=42, days=6)

    def natural():
        return make_natural(seed=42, days=6, demo=True)

    alone = []
    for build in (lab, natural):
        engine = build()
        engine.run_until()
        alone.append((engine.store.events(), engine.state))
        engine.close()
    for order in ((0, 1), (1, 0)):
        pair = [lab(), natural()]
        while not all(engine.finished for engine in pair):
            for index in order:
                pair[index].next_event()
        for index, engine in enumerate(pair):
            assert engine.store.events() == alone[index][0]
            assert engine.state == alone[index][1]
            engine.close()
    assert "supply" in PHASES and PHASES != NATURAL_PHASES


def test_profile_and_meaningful_settings_are_part_of_the_natural_seal():
    base = natural_manifest()
    assert natural_manifest(seconds_per_day=600).content_sha256 == base.content_sha256
    assert natural_manifest(run_id="lain").world_id == base.world_id
    for change in ({"seed": 43}, {"days": 29}, {"energy_ae": 90_000}, {"placement": "kontrol"}):
        assert natural_manifest(**change).content_sha256 != base.content_sha256


def test_old_lab_recording_continues_under_the_new_engine(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_engine(path, seed=42, days=8)
    engine.run_until(3)
    text = json.dumps({k: v for k, v in body_of(engine.manifest).items() if k not in ("world_kind", "guidance")})
    engine.store._db.execute("UPDATE meta SET value = ? WHERE key = 'manifest'", (text,))
    engine.close()
    resumed, whole = reopen_engine(path), make_engine(seed=42, days=8)
    resumed.run_until()
    whole.run_until()
    assert seal(resumed) == seal(whole)
    resumed.close()
    whole.close()
