from __future__ import annotations

from typing import Any, Literal

from .aether import Ledger
from .agents import category_of
from .gateway import Gateway
from .models import Category, Observation, ProviderResult, RouteGrant, Source, Strict

RULE = "aturan"
MIN_PAIRS = 20
TARGET_PERCENT = 90
MIN_GAIN_PERCENT = 10
MAX_LAG_PERCENT = 2
WINDOWS_TO_DEMOTE = 2
GRANT_USES = 5

FailureCause = Literal["kebijakan", "anggaran", "provider", "instruksi", "data", "lingkungan", "kapabilitas"]


class Evidence(Strict):
    trial_id: str
    mode: Literal["fixture", "live"]
    category: Category
    window: int
    comparator: str
    candidate: str
    versions: dict[str, str]
    sample_ids: list[str]
    complete: int
    dropped: dict[str, int] = {}
    comparator_success: int
    candidate_success: int
    comparator_cost_ae: int
    candidate_cost_ae: int

    @property
    def comparator_percent(self) -> float:
        return 100 * self.comparator_success / self.complete if self.complete else 0.0

    @property
    def candidate_percent(self) -> float:
        return 100 * self.candidate_success / self.complete if self.complete else 0.0

    @property
    def gain(self) -> float:
        return self.candidate_percent - self.comparator_percent


class Grant(Strict):
    candidate: str
    version: str
    remaining: int = GRANT_USES


class Right(Strict):
    default: str
    grant: Grant | None = None
    streak: int = 0
    streak_for: str | None = None
    streak_samples: list[str] = []
    cooldown: int = 0


class Change(Strict):
    at: str
    trial_id: str | None
    category: Category
    action: Literal["promosi", "promosi_ditolak", "demosi", "jendela_dicatat", "jeda", "dicabut", "dialihkan"]
    detail: str


class RoutingState(Strict):
    mode: Literal["fixture", "live"]
    rights: dict[Category, Right] = {}
    restricted: bool = False
    history: list[Change] = []


def classify_failure(decision: dict[str, Any], met_benchmark: bool, rule_met_benchmark: bool) -> FailureCause | None:
    outcome, reason = decision["outcome"], decision["reason"] or ""
    if outcome in ("refused", "filtered", "local_block"):
        return "kebijakan"
    if outcome == "budget_denied":
        return "anggaran"
    if outcome in ("rate_limited", "unavailable", "unknown"):
        return "provider"
    if outcome == "invalid":
        return "data" if reason == "tidak_ada_rencana_aktif" else "instruksi"
    if met_benchmark:
        return None
    return "kapabilitas" if rule_met_benchmark else "lingkungan"


def _right(state: RoutingState, evidence: Evidence) -> Right:
    if evidence.mode != state.mode:
        raise ValueError(f"bukti {evidence.mode} tidak boleh mengubah hak {state.mode}")
    right = state.rights.setdefault(evidence.category, Right(default=evidence.comparator))
    if right.default != evidence.comparator:
        raise ValueError(f"pembanding harus {right.default}, yang berlaku untuk tugas {evidence.category}")
    return right


def _log(state: RoutingState, at: str, evidence: Evidence, action: str, detail: str) -> None:
    state.history.append(
        Change(at=at, trial_id=evidence.trial_id, category=evidence.category, action=action, detail=detail)
    )


def _doubts(pilot: Evidence, confirm: Evidence) -> str | None:
    pair = (pilot, confirm)
    if any((e.comparator, e.candidate, e.versions) != (pilot.comparator, pilot.candidate, pilot.versions) for e in pair):
        return "pilot dan konfirmasi memakai versi berbeda"
    if set(pilot.sample_ids) & set(confirm.sample_ids):
        return "konfirmasi memakai sampel pilot"
    for name, e in (("pilot", pilot), ("konfirmasi", confirm)):
        if e.complete < MIN_PAIRS:
            return f"{name} hanya {e.complete} pasangan lengkap dari {MIN_PAIRS}"
        if e.candidate_percent < TARGET_PERCENT:
            return f"{name} mencapai {e.candidate_percent:.0f}%, di bawah {TARGET_PERCENT}%"
        if e.gain < MIN_GAIN_PERCENT:
            return f"{name} hanya unggul {e.gain:.0f} poin, perlu {MIN_GAIN_PERCENT}"
    return None


def consider_promotion(state: RoutingState, pilot: Evidence, confirm: Evidence, at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    right = _right(state, pilot)
    if right.cooldown:
        _log(state, at, pilot, "jeda", "perubahan sebelumnya masih dalam masa jeda")
        return state
    doubt = _doubts(pilot, confirm)
    if doubt:
        _log(state, at, confirm, "promosi_ditolak", doubt)
        return state
    right.grant = Grant(candidate=pilot.candidate, version=pilot.versions[pilot.candidate])
    detail = f"{pilot.candidate} boleh dipakai {GRANT_USES} keputusan, unggul {pilot.gain:.0f} dan {confirm.gain:.0f} poin"
    _log(state, at, confirm, "promosi", detail)
    return state


def review_window(state: RoutingState, evidence: Evidence, at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    right = _right(state, evidence)
    if right.cooldown:
        right.cooldown -= 1
        _log(state, at, evidence, "jeda", f"sisa jeda {right.cooldown} jendela")
        return state
    fresh = not set(evidence.sample_ids) & set(right.streak_samples)
    good = (
        evidence.complete >= MIN_PAIRS
        and evidence.candidate_percent >= TARGET_PERCENT
        and evidence.gain >= -MAX_LAG_PERCENT
    )
    detail = f"{evidence.candidate} {evidence.candidate_percent:.0f}%, {evidence.comparator} {evidence.comparator_percent:.0f}%"
    if not good or not fresh:
        right.streak, right.streak_for, right.streak_samples = 0, None, []
        _log(state, at, evidence, "jendela_dicatat", f"{detail}, {'belum memenuhi syarat' if fresh else 'sampel berulang'}")
        return state
    if right.streak_for != evidence.candidate:
        right.streak, right.streak_samples = 0, []
    right.streak += 1
    right.streak_for = evidence.candidate
    right.streak_samples = right.streak_samples + evidence.sample_ids
    if right.streak < WINDOWS_TO_DEMOTE:
        _log(state, at, evidence, "jendela_dicatat", f"{detail}, memenuhi syarat {right.streak}/{WINDOWS_TO_DEMOTE}")
        return state
    state.rights[evidence.category] = Right(default=evidence.candidate, cooldown=1)
    _log(state, at, evidence, "demosi", f"{detail}, default menjadi {evidence.candidate}")
    return state


def revoke_stale(state: RoutingState, versions: dict[str, str], at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    for category, right in state.rights.items():
        if right.grant and versions.get(right.grant.candidate) != right.grant.version:
            detail = f"versi atau tarif {right.grant.candidate} berubah, perlu bukti baru"
            state.history.append(Change(at=at, trial_id=None, category=category, action="dicabut", detail=detail))
            right.grant = None
    return state


def effective(state: RoutingState, category: Category) -> str:
    right = state.rights.get(category)
    if right is None or state.restricted:
        return RULE
    return right.grant.candidate if right.grant and right.grant.remaining > 0 else right.default


def snapshot(state: RoutingState) -> tuple[dict[Category, str], dict[Category, RouteGrant]]:
    routes: dict[Category, str] = {}
    grants: dict[Category, RouteGrant] = {}
    for category in ("routine", "crisis"):
        right = state.rights.get(category)
        routes[category] = RULE if right is None or state.restricted else right.default
        if right and right.grant and not state.restricted:
            grants[category] = RouteGrant(candidate=right.grant.candidate, uses=right.grant.remaining)
    return routes, grants


def hand_over_grants(state: RoutingState, run_id: str, at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    if state.restricted:
        return state
    for category, right in state.rights.items():
        if right.grant:
            detail = f"{right.grant.remaining} keputusan {right.grant.candidate} dialihkan ke {run_id}"
            state.history.append(Change(at=at, trial_id=None, category=category, action="dialihkan", detail=detail))
            right.grant = None
    return state


class RoutedProvider:
    def __init__(self, defaults: dict[Category, Gateway], premium: dict[Category, Gateway], ledger: Ledger):
        self.defaults = defaults
        self.premium = premium
        self.ledger = ledger

    @property
    def source(self) -> Source:
        return next(iter([*self.defaults.values(), *self.premium.values()])).source

    def _gateways(self, obs: Observation) -> list[Gateway]:
        category = category_of(obs.triggers)
        return [routes[category] for routes in (self.premium, self.defaults) if category in routes]

    def handles(self, decision_id: str, obs: Observation) -> bool:
        return any(gateway.handles(decision_id, obs) for gateway in self._gateways(obs))

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult:
        result = None
        for gateway in self._gateways(obs):
            result = gateway.decide(decision_id, obs)
            never_left = result.outcome == "budget_denied" or result.reason == "belum_terkirim"
            if not never_left or result.reason == "stop_paid":
                break
        return result

    def lost(self, decision_id: str) -> ProviderResult:
        found = [gateway.lost(decision_id) for gateway in [*self.premium.values(), *self.defaults.values()]]
        return next((r for r in found if r.attempt and r.attempt.billing_status != "released"), found[0])

