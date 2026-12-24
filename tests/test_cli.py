import pytest

from first_commit import __version__
from first_commit.cli import main


def test_entry_point_prints_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert __version__ in capsys.readouterr().out
