import json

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
        "versions": {name: VERSIONS.get(name, name) for name in (comparator, candidate)},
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
    ("outcome", "reason", "met", "cause"),
    [
        ("refused", None, False, "kebijakan"),
        ("filtered", None, False, "kebijakan"),
        ("budget_denied", "saldo_run", False, "anggaran"),
        ("unavailable", "timeout", False, "provider"),
        ("invalid", "json_invalid", False, "instruksi"),
        ("invalid", "tidak_ada_rencana_aktif", False, "data"),
        ("ok", None, True, None),
        ("ok", None, False, "kapabilitas"),
    ],
)
def test_failures_are_sorted_by_cause(outcome, reason, met, cause):
    assert classify_failure(outcome, reason, met) == cause


LIVE = {"mode": "live"}


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"mode": "fixture"}, "mode"),
        ({"category": "routine"}, "kategori"),
        ({"candidate": "lain", "versions": {"murah": "murah-1", "lain": "lain-1"}}, "kandidat"),
        ({"comparator": "lain", "versions": {"lain": "lain-1", "mahal": "mahal-1"}}, "pembanding"),
        ({"versions": {"murah": "murah-1", "mahal": "tarif-2+pasar-id-2"}}, "versi berbeda"),
        ({"versions": {"murah": "tarif-2+pasar-id-1", "mahal": "mahal-1"}}, "versi berbeda"),
        ({"evaluation_version": "uji-1"}, "aturan evaluasi"),
        ({"versions": {"murah": "murah-1"}}, "versi berbeda"),
        ({"sample_ids": [f"2-{i}" for i in range(19)] + ["1-0"]}, "sampel pilot"),
        ({"sample_ids": [f"2-{i}" for i in range(19)] + ["2-0"]}, "sampel"),
        ({"sample_ids": [f"2-{i}" for i in range(19)]}, "sampel"),
        ({"candidate_success": 21}, "jumlah"),
    ],
)
def test_l2_confirmation_must_match_the_pilot_in_every_fact(change, reason):
    pilot, confirm = evidence(10, 20, **LIVE), evidence(10, 20, window=2, **{**LIVE, **change})
    state = consider_promotion(RoutingState(mode="live"), pilot, confirm, "kini")
    assert state.rights["crisis"].grant is None and state.rights["crisis"].default == "murah"
    assert "routine" not in state.rights
    assert (state.history[-1].action, state.history[-1].category) == ("promosi_ditolak", "crisis")
    assert reason in state.history[-1].detail
    reloaded = RoutingState.model_validate_json(state.model_dump_json())
    assert snapshot(revoke_stale(reloaded, VERSIONS, "nanti"))[1] == {}


def test_l2_evidence_from_an_older_rule_is_refused_even_when_both_agree():
    old = {**LIVE, "evaluation_version": "uji-1"}
    state = consider_promotion(RoutingState(mode="live"), evidence(10, 20, **old), evidence(10, 20, 2, **old), "kini")
    assert state.rights["crisis"].grant is None and "aturan evaluasi" in state.history[-1].detail


def test_l2_matching_live_windows_still_promote():
    state = consider_promotion(RoutingState(mode="live"), evidence(10, 20, **LIVE), evidence(10, 20, 2, **LIVE), "kini")
    grant = state.rights["crisis"].grant
    assert (grant.candidate, grant.remaining, grant.mode, grant.category) == ("mahal", 5, "live", "crisis")


def demote(window, **changes):
    values = {"comparator": "mahal", "candidate": "murah", "comparator_cost_ae": 1000, "candidate_cost_ae": 100, **LIVE}
    return evidence(19, 20, window, **{**values, **changes})


def restarted(state):
    return RoutingState.model_validate_json(state.model_dump_json())


@pytest.mark.parametrize(
    "changes",
    [
        {"versions": {"mahal": "mahal-1", "murah": "murah-2"}},
        {"versions": {"mahal": "mahal-2", "murah": "murah-1"}},
    ],
)
def test_l2_a_new_version_needs_its_own_two_windows(changes):
    state = review_window(RoutingState(mode="live"), demote(1), "kini")
    state = review_window(restarted(state), demote(2, **changes), "kini")
    assert (effective(state, "crisis"), state.rights["crisis"].streak) == ("mahal", 1)
    assert "versi" in state.history[-1].detail
    repeated = review_window(restarted(state), demote(2, **changes), "kini")
    assert effective(repeated, "crisis") == "mahal" and repeated.rights["crisis"].streak == 0
    state = review_window(restarted(state), demote(3, **changes), "kini")
    assert effective(state, "crisis") == "murah" and state.rights["crisis"].cooldown == 1


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"evaluation_version": "uji-1"}, "aturan evaluasi"),
        ({"versions": {"murah": "murah-1"}}, "versi"),
        ({"sample_ids": [f"2-{i}" for i in range(19)]}, "sampel"),
        ({"sample_ids": [f"2-{i}" for i in range(19)] + ["2-0"]}, "sampel"),
        ({"sample_ids": [f"1-{i}" for i in range(20)]}, "berulang"),
        ({"candidate_success": 21}, "jumlah"),
        ({"candidate_unsettled": 1}, "biaya"),
        ({"candidate_cost_ae": 1200}, "biaya"),
        ({"complete": 19, "sample_ids": [f"2-{i}" for i in range(19)], "comparator_success": 18, "candidate_success": 19}, "syarat"),
    ],
)
def test_l2_an_unsound_second_window_cannot_demote(changes, reason):
    first = review_window(RoutingState(mode="live"), demote(1), "kini")
    state = review_window(restarted(first), demote(2, **changes), "kini")
    assert (effective(state, "crisis"), state.rights["crisis"].streak) == ("mahal", 0)
    assert reason in state.history[-1].detail


def test_l2_windows_of_another_task_or_mode_do_not_add_up():
    state = review_window(RoutingState(mode="live"), demote(1), "kini")
    state = review_window(state, demote(2, category="routine"), "kini")
    assert [state.rights[c].streak for c in ("crisis", "routine")] == [1, 1]
    with pytest.raises(ValueError, match="fixture"):
        review_window(state, demote(3, mode="fixture"), "kini")
    with pytest.raises(ValueError, match="pembanding harus mahal"):
        review_window(state, demote(3, comparator="lain", versions={"lain": "l", "murah": "murah-1"}), "kini")


def test_l2_a_streak_saved_before_versions_were_kept_starts_over():
    state = review_window(RoutingState(mode="live"), demote(1), "kini")
    saved = state.model_dump(mode="json")
    saved["rights"]["crisis"].pop("streak_proof", None)
    state = review_window(RoutingState.model_validate_json(json.dumps(saved)), demote(2), "kini")
    assert (effective(state, "crisis"), state.rights["crisis"].streak) == ("mahal", 1)


def test_l2_an_unsound_window_does_not_use_up_the_pause():
    state = review_window(review_window(RoutingState(mode="live"), demote(1), "kini"), demote(2), "kini")
    assert (effective(state, "crisis"), state.rights["crisis"].cooldown) == ("murah", 1)
    up = {"comparator": "murah", "candidate": "mahal", **LIVE}
    held = review_window(state, evidence(10, 20, 3, evaluation_version="uji-1", **up), "kini")
    assert held.rights["crisis"].cooldown == 1
    assert review_window(state, evidence(10, 20, 3, **up), "kini").rights["crisis"].cooldown == 0
