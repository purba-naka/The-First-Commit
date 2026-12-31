"""Menghentikan dunia percobaan sebentar setiap kali pilot membuka harinya, karena keduanya memakai kunci yang sama.

Berjalan sebagai root lewat first-commit-coba-jeda.service. Terhadap pilot hanya membaca keeper.json dan catatan pengawas.
Hanya menyalakan lagi yang ia hentikan sendiri. Selesai sendiri setelah pilot ditutup pengawasnya.
"""

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PILOT = Path("/var/lib/first-commit/runs/pilot/keeper.json")
DRILLS = Path("/var/log/first-commit-latihan")
HELD = Path("/run/first-commit-coba-jeda")
LEAD, EVERY = 100, 5


def must_wait(status: str | None, active: bool, now: float) -> bool:
    """Ragu berarti menunggu: pilot didahulukan bila keadaannya tidak terbaca, terlambat atau sedang mati sebentar."""
    if not active or status is None:
        return True
    try:
        due = datetime.fromisoformat(json.loads(status)["next_at"]).timestamp()
    except (ValueError, KeyError, TypeError):
        return True
    return due - now < LEAD


def systemctl(*args: str) -> str:
    return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=400).stdout.strip()


def pilot_over() -> bool:
    return (DRILLS / "SELESAI").exists() or (DRILLS / "BERHENTI").exists()


def main() -> int:
    while True:
        over = pilot_over()
        try:
            status = PILOT.read_text(encoding="utf-8")
        except OSError:
            status = None
        wait = not over and must_wait(status, systemctl("is-active", "first-commit") == "active", time.time())
        if wait and systemctl("is-active", "first-commit-coba") in ("active", "activating"):
            HELD.touch()
            systemctl("stop", "first-commit-coba")
            print("percobaan dijeda untuk pilot", flush=True)
        elif not wait and HELD.exists():
            systemctl("start", "first-commit-coba")
            HELD.unlink()
            print("percobaan dilanjutkan", flush=True)
        if over:
            systemctl("disable", "first-commit-coba-jeda")
            print("pilot sudah ditutup, jeda tidak diperlukan lagi", flush=True)
            return 0
        time.sleep(EVERY)


if __name__ == "__main__":
    sys.exit(main())
