import json

import pytest

from first_commit import __version__
from first_commit.cli import main


@pytest.fixture
def cli(tmp_path, capsys):
    def call(command, *args, code=0):
        assert main([command, "--runs-dir", str(tmp_path / "runs"), *args]) == code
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


def test_failures_are_reported_without_traceback(cli):
    assert "belum ada run" in cli("replay", code=1)
    assert "PR 04" in cli("run", "--mode", "live", code=1)
    assert "tidak ditemukan" in cli("run", "--scenario", "tidak_ada", code=1)
