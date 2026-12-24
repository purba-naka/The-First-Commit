import csv
import json
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit.aether import Ledger
from first_commit.experiment import ExperimentStopped
from first_commit.live import LiveAccess
from first_commit.selfhood import compare, create_selfhood_design, run_selfhood, variety, verdicts
from first_commit.settings import Settings
from helpers import FakeClock

WISH = "Saya ingin jadi penjaga air yang sabar."


@pytest.fixture
def server():
    fake = FakeCosmosin()
    fake.portrait = completion(content={"jati_diri": WISH})
    yield fake
    fake.close()


def quiet(_):
    pass


def access_for(tmp_path, server, model=MODEL):
    settings = Settings(model=model, live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr(KEY))
    return LiveAccess(settings, server.client(), tmp_path / "private" / "billing.sqlite")


def design(tmp_path, live=False, cap=400_000, total=0, seeds=(42,)):
    return create_selfhood_design(
        tmp_path / "experiments", list(seeds), FakeClock(), cap, 300, total, MODEL if live else None
    )


def test_offline_comparison_is_complete_and_warns_about_fixtures(tmp_path):
    path, plan = design(tmp_path)
    rows = run_selfhood(path, FakeClock(), log=quiet)
    assert [r["group"] for r in rows] == ["tanpa", "jati_diri"]
    assert (rows[0]["portraits"], rows[1]["portraits"]) == (0, 10)
    assert rows[0]["score"] == rows[1]["score"]
    text = (path / "decision.md").read_text(encoding="utf-8")
    assert "bukan bukti perilaku model" in text and "Berpengaruh: tidak" in text
    voices = list(csv.DictReader((path / "portraits.csv").open(encoding="utf-8")))
    assert len(voices) == 10 and all(v["day"] == "1" for v in voices)


def test_live_groups_share_the_locked_prompt_and_differ_only_in_identity(tmp_path, server):
    path, plan = design(tmp_path, live=True, cap=40_000, total=100_000)
    access = access_for(tmp_path, server)
    rows = run_selfhood(path, FakeClock(), access, quiet)
    assert len(rows) == 2
    decisions = [body for _, body, _ in server.posts if "jati_diri" not in body["messages"][0]["content"]]
    assert len({body["messages"][0]["content"] for body in decisions}) == 1
    identities = {json.loads(body["messages"][1]["content"])["who_you_are"]["identity"] for body in decisions}
    assert identities == {None, WISH}
    assert len(server.posts) - len(decisions) == 10
    ledger = Ledger(access.ledger_path, "live", FakeClock())
    attempts = ledger.statement()["attempts"]
    assert {a["pool"] for a in attempts} == {"research"}
    assert sum(r["cost_ae"] for r in rows) == sum(a["actual_ae"] for a in attempts) <= 100_000
    assert ledger.audit() == [] and ledger.stop_reason is None
    ledger.close()
    before = len(server.posts)
    assert run_selfhood(path, FakeClock(), access, quiet) == rows
    assert len(server.posts) == before


def test_live_total_cap_and_model_are_enforced(tmp_path, server):
    path, _ = design(tmp_path, live=True, cap=40_000, total=45_000)
    with pytest.raises(ExperimentStopped, match="hampir tercapai"):
        run_selfhood(path, FakeClock(), access_for(tmp_path, server), quiet)
    count = len(server.posts)
    with pytest.raises(ExperimentStopped, match="butuh akses live"):
        run_selfhood(path, FakeClock(), access_for(tmp_path, server, "gpt-6-luna"), quiet)
    assert len(server.posts) == count


def test_variety_and_verdict_thresholds(tmp_path):
    assert variety([("a",)] * 4) == 0 and variety([]) == 0
    assert variety([("a",), ("b",), ("c",), ("d",)]) == 75
    _, plan = design(tmp_path)
    base = {"seed": 42, "score": 285, "worst_household": 27, "crisis_days_met": 80, "plan_variety": 50, "cost_ae": 1}

    def judged(**change):
        return verdicts(plan, compare([{**base, "group": "tanpa"}, {**base, "group": "jati_diri", **change}]))

    assert judged(score=279, plan_variety=60) == {"aman": True, "berpengaruh": True}
    assert judged(score=278)["aman"] is False
    assert judged(worst_household=26)["aman"] is False
    assert judged(plan_variety=59)["berpengaruh"] is False
