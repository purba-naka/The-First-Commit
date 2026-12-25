import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = """
import http.client, pathlib, sys
def refuse(self):
    raise SystemExit("mencoba menghubungi provider")
http.client.HTTPSConnection.connect = refuse
import first_commit
assert pathlib.Path(first_commit.__file__).is_relative_to(sys.argv[1]), first_commit.__file__
from first_commit.cli import main
raise SystemExit(main(sys.argv[2:]))
"""


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv tidak tersedia untuk membangun wheel")
    root = tmp_path_factory.mktemp("wheel")
    built = subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(root / "dist"), str(ROOT)], capture_output=True, text=True, check=False
    )
    if built.returncode and "hatchling" in built.stderr:
        pytest.skip("backend build belum ada di cache dan jaringan tidak tersedia")
    assert built.returncode == 0, built.stderr
    with zipfile.ZipFile(next((root / "dist").glob("*.whl"))) as wheel:
        wheel.extractall(root / "paket")
    return root / "paket"


@pytest.fixture
def call(installed, tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FIRST_COMMIT", "PYTHON"))}
    env |= {"PYTHONPATH": str(installed), "PYTHONUTF8": "1"}

    def run(*args, code=0):
        done = subprocess.run(
            [sys.executable, "-c", GUARD, str(installed), *args],
            cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", check=False,
        )
        assert done.returncode == code, done.stderr
        return done.stdout if code == 0 else done.stderr

    return run


def test_t12_wheel_runs_both_worlds_outside_the_repo(call, tmp_path):
    assert not (tmp_path / "scenarios").exists()
    call("run", "--world", "natural", "--fixtures", "natural_observe_demo", "--days", "6", "--until", "3")
    assert "catatan status 60" in call("resume")
    assert call("report", "--agent", "a03", "--day", "3").startswith("a03 · hari 3 · tidur")
    assert "0 tagihan" in call("replay", "--offline")
    call("run", "--scenario", "pasar_fajar_ketat", "--fixtures", "contoh_krisis", "--days", "6")
    assert "0 tagihan" in call("replay", "--offline")
    assert "300 permintaan" in call("estimate", "--model", "deepseek-v4.1-flash-1214")
    assert {p.name for p in tmp_path.iterdir()} == {"runs"}


def test_an_explicit_scenario_file_still_wins(call, tmp_path):
    own = (ROOT / "scenarios" / "natural" / "natural_quiet.json").read_text(encoding="utf-8")
    (tmp_path / "milikku.json").write_text(own.replace("natural_quiet", "milikku_sendiri"), encoding="utf-8")
    assert "milikku_sendiri" in call("run", "--world", "natural", "--fixtures", "milikku.json", "--days", "2")
    assert "maupun di paket" in call("run", "--world", "natural", "--fixtures", "tidak_ada", code=1)
