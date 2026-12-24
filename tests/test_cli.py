import json

import pytest

from first_commit import __version__
from first_commit.cli import main


@pytest.fixture
def cli(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def call(command, *args, code=0):
        assert main([command, *args]) == code
        captured = capsys.readouterr()
        return captured.out if code == 0 else captured.err

    call.runs = tmp_path / "runs"
    return call


def test_entry_point_prints_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_run_pause_resume_and_replay(cli):
    assert "hari 12/30" in cli("run", "--until", "12")
    cli("pause")
    assert "dijeda" in cli("run-until", "--day", "20")
    assert "hari 13/30" in cli("step-day")
    assert "hari 30/30 · selesai" in cli("resume")
    assert "replay cocok" in cli("replay", "--offline")

    run = next(cli.runs.iterdir())
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    events = [json.loads(line) for line in (run / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {e["world_id"] for e in events} == {manifest["world_id"]}
    assert json.loads((run / "checkpoint.json").read_text(encoding="utf-8"))["day"] == 30


def test_report_and_case(cli):
    cli("run", "--scenario", "pasar_fajar_ketat", "--fixtures", "contoh_krisis")
    assert "hari kebutuhan terpenuhi" in cli("report")
    case = cli("report", "--agent", "nova", "--day", "11")
    assert "h01-k0011 · sumber fixture" in case
    assert "produksi air per produsen 3 menjadi 1" in case
    assert "dipakai bersama" in cli("report", "--agent", "nova", code=1)
    assert "tidak ada" in cli("report", "--agent", "zorg", "--day", "3", code=1)
    assert "replay cocok · hari 10 sampai 30" in cli("replay", "--from-day", "10")


def test_billing_statement_reconciles_the_sample_run(cli):
    cli("run", "--fixtures", "contoh_krisis")
    text = cli("billing", "--invoice-usd", "0.002")
    assert "bukan uang nyata" in text
    assert "audit log   cocok" in text
    assert "final 1620 · tertahan 500" in text
    assert "faktur      2000 Æ, selisih 380 Æ" in text
    assert "biaya 80 Æ · status settled" in cli("report", "--agent", "raka", "--day", "11")
    assert "1620 Æ final, 500 Æ tertahan" in cli("report")
    assert not (cli.runs.parent / "private").exists()
    assert "0 Æ terpakai" in cli("billing", "--live")


def test_kill_switch_survives_between_commands(cli):
    assert "berhenti, uji" in cli("stop-paid", "--reason", "uji")
    assert "BIAYA NYATA" in cli("billing", "--live")
    assert "diizinkan" in cli("allow-paid")


def test_models_lists_catalog_without_printing_keys(cli, monkeypatch):
    monkeypatch.setenv("FIRST_COMMIT_MODEL", "gpt-6-luna")
    monkeypatch.setenv("FIRST_COMMIT_COSMOSIN_API_KEY", "sk-cos-rahasia")
    text = cli("models")
    assert "→ gpt-6-luna" in text and "kimi-k3:eco" in text and "deepseek-v4.1-flash-1214" in text
    assert "sk-cos-rahasia" not in text
    assert "belum siap live: FIRST_COMMIT_CYCLE_CAP_USD, FIRST_COMMIT_LIVE=on" in text


def test_failures_are_reported_without_traceback(cli):
    assert "belum ada run" in cli("replay", code=1)
    assert "mode live belum siap: FIRST_COMMIT_MODEL" in cli("run", "--mode", "live", code=1)
    assert "zorg tidak ada" in cli("run", "--mode", "live", "--api-agents", "nova,zorg", code=1)
    assert "belum siap" in cli("preflight", code=1)
    assert "tidak ditemukan" in cli("run", "--scenario", "tidak_ada", code=1)
