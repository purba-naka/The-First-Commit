import pytest

from first_commit.routing import (
    Evidence,
    RoutingState,
    classify_failure,
    consider_promotion,
    effective,
    hand_over_grants,
    review_window,
    revoke_stale,
    snapshot,
)

VERSIONS = {"murah": "murah-1", "mahal": "mahal-1", "aturan": "baseline"}


def evidence(comparator_wins, candidate_wins, window=1, complete=20, comparator="murah", candidate="mahal", **extra):
    values = {
        "trial_id": "t",
        "mode": "fixture",
        "category": "crisis",
        "window": window,
        "comparator": comparator,
        "candidate": candidate,
        "versions": {name: VERSIONS[name] for name in (comparator, candidate)},
        "sample_ids": [f"{window}-{i}" for i in range(complete)],
        "complete": complete,
        "comparator_success": comparator_wins,
        "candidate_success": candidate_wins,
        "comparator_cost_ae": 100,
        "candidate_cost_ae": 1000,
    }
    return Evidence(**{**values, **extra})


def promote(pilot, confirm):
    return consider_promotion(RoutingState(mode="fixture"), pilot, confirm, "kini")


def test_promotion_is_limited_and_needs_both_windows():
    state = promote(evidence(16, 18), evidence(16, 19, window=2))
    assert effective(state, "crisis") == "mahal"
    assert effective(state, "routine") == "aturan"
    grant = state.rights["crisis"].grant
    assert (grant.remaining, state.rights["crisis"].default) == (5, "murah")


@pytest.mark.parametrize(
    ("pilot", "confirm", "reason"),
    [
        (evidence(10, 17), evidence(10, 20, window=2), "di bawah 90%"),
        (evidence(17, 18), evidence(10, 20, window=2), "hanya unggul 5"),
        (evidence(10, 20), evidence(17, 18, window=2), "konfirmasi hanya unggul"),
        (evidence(10, 19, complete=19), evidence(10, 20, window=2), "19 pasangan"),
        (evidence(10, 20), evidence(10, 20), "sampel pilot"),
        (evidence(10, 20), evidence(10, 20, window=2, versions={"murah": "x", "mahal": "mahal-2"}), "versi berbeda"),
    ],
)
def test_doubtful_evidence_keeps_the_current_model(pilot, confirm, reason):
    state = promote(pilot, confirm)
    assert effective(state, "crisis") == "murah"
    assert state.history[-1].action == "promosi_ditolak" and reason in state.history[-1].detail


def cheaper(rule_wins, model_wins, window, **extra):
    return evidence(model_wins, rule_wins, window, comparator="murah", candidate="aturan", **extra)


def test_demotion_needs_two_good_windows_in_a_row_then_waits():
    state = RoutingState(mode="fixture")
    for window, wins in ((1, (19, 19)), (2, (17, 17)), (3, (19, 19))):
        state = review_window(state, cheaper(*wins, window), "kini")
        assert effective(state, "crisis") == "murah"
    state = review_window(state, cheaper(20, 20, 4), "kini")
    assert effective(state, "crisis") == "aturan"
    assert state.rights["crisis"].cooldown == 1

    up = evidence(10, 20, 5, comparator="aturan", candidate="mahal")
    paused = consider_promotion(state, up, evidence(10, 20, 6, comparator="aturan", candidate="mahal"), "kini")
    assert effective(paused, "crisis") == "aturan" and paused.history[-1].action == "jeda"
    waited = review_window(state, evidence(19, 19, 7, comparator="aturan", candidate="murah"), "kini")
    assert waited.rights["crisis"].cooldown == 0


def test_lag_above_two_points_or_repeated_samples_do_not_count():
    big = {"complete": 100}
    first = review_window(RoutingState(mode="fixture"), cheaper(95, 98, 1, **big), "kini")
    assert first.rights["crisis"].streak == 0
    first = review_window(RoutingState(mode="fixture"), cheaper(96, 98, 1, **big), "kini")
    assert first.rights["crisis"].streak == 1
    again = review_window(first, cheaper(96, 98, 1, **big), "kini")
    assert again.rights["crisis"].streak == 0 and "berulang" in again.history[-1].detail


def test_energy_restriction_is_temporary():
    state = promote(evidence(10, 20), evidence(10, 20, window=2))
    limited = state.model_copy(update={"restricted": True})
    assert effective(limited, "crisis") == "aturan"
    assert snapshot(limited) == ({"routine": "aturan", "crisis": "aturan"}, {})
    assert effective(limited.model_copy(update={"restricted": False}), "crisis") == "mahal"


def test_new_price_or_version_revokes_the_grant():
    state = promote(evidence(10, 20), evidence(10, 20, window=2))
    assert effective(revoke_stale(state, VERSIONS, "kini"), "crisis") == "mahal"
    changed = revoke_stale(state, {**VERSIONS, "mahal": "mahal-2"}, "kini")
    assert effective(changed, "crisis") == "murah" and changed.history[-1].action == "dicabut"


def test_grant_moves_to_one_run_only():
    state = promote(evidence(10, 20), evidence(10, 20, window=2))
    routes, grants = snapshot(state)
    assert routes == {"routine": "aturan", "crisis": "murah"}
    assert (grants["crisis"].candidate, grants["crisis"].uses) == ("mahal", 5)
    assert snapshot(hand_over_grants(state, "run-1", "kini"))[1] == {}


def test_fixture_evidence_cannot_change_live_rights():
    with pytest.raises(ValueError, match="fixture"):
        consider_promotion(RoutingState(mode="live"), evidence(10, 20), evidence(10, 20, window=2), "kini")
    state = review_window(RoutingState(mode="fixture"), cheaper(20, 20, 1), "kini")
    with pytest.raises(ValueError, match="pembanding harus murah"):
        review_window(state, evidence(20, 20, 2, comparator="mahal", candidate="aturan"), "kini")


@pytest.mark.parametrize(
    ("outcome", "reason", "met", "rule_met", "cause"),
    [
        ("refused", None, False, True, "kebijakan"),
        ("filtered", None, False, True, "kebijakan"),
        ("budget_denied", "saldo_run", False, True, "anggaran"),
        ("unavailable", "timeout", False, True, "provider"),
        ("invalid", "json_invalid", False, True, "instruksi"),
        ("invalid", "tidak_ada_rencana_aktif", False, True, "data"),
        ("ok", None, True, True, None),
        ("ok", None, False, False, "lingkungan"),
        ("ok", None, False, True, "kapabilitas"),
    ],
)
def test_failures_are_sorted_by_cause(outcome, reason, met, rule_met, cause):
    assert classify_failure({"outcome": outcome, "reason": reason}, met, rule_met) == cause
