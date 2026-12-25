from __future__ import annotations

from typing import Literal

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
EVALUATION_VERSION = "uji-2"

FailureCause = Literal["kebijakan", "anggaran", "provider", "instruksi", "data", "kapabilitas"]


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
    comparator_unsettled: int = 0
    candidate_unsettled: int = 0
    evaluation_version: str = EVALUATION_VERSION

    @property
    def identity(self) -> dict[str, str]:
        return {
            "mode": self.mode,
            "kategori": self.category,
            "pembanding": self.comparator,
            "kandidat": self.candidate,
            "versi pembanding": self.versions.get(self.comparator, ""),
            "versi kandidat": self.versions.get(self.candidate, ""),
            "aturan evaluasi": self.evaluation_version,
        }

    @property
    def flaw(self) -> str | None:
        if not (self.versions.get(self.comparator) and self.versions.get(self.candidate)):
            return "versi kandidat atau pembanding tidak tercatat"
        if self.evaluation_version != EVALUATION_VERSION:
            return f"aturan evaluasi {self.evaluation_version} bukan {EVALUATION_VERSION}"
        if len(set(self.sample_ids)) != len(self.sample_ids) or not 0 <= self.complete <= len(self.sample_ids):
            return "daftar sampel berulang atau tidak lengkap"
        if not all(0 <= wins <= self.complete for wins in (self.comparator_success, self.candidate_success)):
            return "jumlah keberhasilan melebihi pasangan lengkap"
        return None

    @property
    def candidate_is_cheaper(self) -> bool:
        if self.comparator_unsettled or self.candidate_unsettled or not self.candidate_success:
            return False
        if self.candidate == RULE:
            return True
        if not self.comparator_success:
            return False
        per_opportunity = self.candidate_cost_ae < self.comparator_cost_ae
        per_success = self.candidate_cost_ae * self.comparator_success < self.comparator_cost_ae * self.candidate_success
        return per_opportunity and per_success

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
    mode: Literal["fixture", "live"] | None = None
    category: Category | None = None
    comparator: str | None = None
    comparator_version: str | None = None
    evaluation_version: str | None = None
    trial_id: str | None = None


class Right(Strict):
    default: str
    grant: Grant | None = None
    streak: int = 0
    streak_for: str | None = None
    streak_samples: list[str] = []
    streak_proof: dict[str, str] = {}
    cooldown: int = 0


class Change(Strict):
    at: str
    trial_id: str | None
    category: Category
    action: Literal["promosi", "promosi_ditolak", "demosi", "jendela_dicatat", "jeda", "dicabut", "dialihkan", "dikembalikan"]
    detail: str


class RoutingState(Strict):
    mode: Literal["fixture", "live"]
    rights: dict[Category, Right] = {}
    restricted: bool = False
    history: list[Change] = []


def classify_failure(outcome: str, reason: str | None, met_benchmark: bool) -> FailureCause | None:
    if outcome in ("refused", "filtered", "local_block"):
        return "kebijakan"
    if outcome == "budget_denied":
        return "anggaran"
    if outcome in ("rate_limited", "unavailable", "unknown"):
        return "provider"
    if outcome == "invalid":
        return "data" if reason == "tidak_ada_rencana_aktif" else "instruksi"
    return None if met_benchmark else "kapabilitas"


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
    if differs := [name for name, value in pilot.identity.items() if confirm.identity[name] != value]:
        versions = all(name.startswith("versi") for name in differs)
        return f"pilot dan konfirmasi memakai {'versi berbeda' if versions else f'{', '.join(differs)} berbeda'}"
    for name, e in (("pilot", pilot), ("konfirmasi", confirm)):
        if e.flaw:
            return f"{name} tidak sah: {e.flaw}"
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
        _log(state, at, pilot, "promosi_ditolak", doubt)
        return state
    right.grant = Grant(
        candidate=pilot.candidate,
        version=pilot.versions[pilot.candidate],
        mode=pilot.mode,
        category=pilot.category,
        comparator=pilot.comparator,
        comparator_version=pilot.versions[pilot.comparator],
        evaluation_version=confirm.evaluation_version,
        trial_id=confirm.trial_id,
    )
    detail = f"{pilot.candidate} boleh dipakai {GRANT_USES} keputusan, unggul {pilot.gain:.0f} dan {confirm.gain:.0f} poin"
    _log(state, at, confirm, "promosi", detail)
    return state


def review_window(state: RoutingState, evidence: Evidence, at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    right = _right(state, evidence)
    if evidence.flaw:
        right.streak, right.streak_for, right.streak_samples, right.streak_proof = 0, None, [], {}
        _log(state, at, evidence, "jendela_dicatat", f"bukti tidak sah: {evidence.flaw}")
        return state
    if right.cooldown:
        right.cooldown -= 1
        _log(state, at, evidence, "jeda", f"sisa jeda {right.cooldown} jendela")
        return state
    changed = [name for name, value in evidence.identity.items() if right.streak_proof.get(name) != value]
    note = ""
    if right.streak and changed:
        note = f", hitungan diulang karena {', '.join(changed)} berubah"
        right.streak, right.streak_samples = 0, []
    fresh = not set(evidence.sample_ids) & set(right.streak_samples)
    good = (
        evidence.complete >= MIN_PAIRS
        and evidence.candidate_percent >= TARGET_PERCENT
        and evidence.gain >= -MAX_LAG_PERCENT
    )
    detail = f"{evidence.candidate} {evidence.candidate_percent:.0f}%, {evidence.comparator} {evidence.comparator_percent:.0f}%"
    doubt = None if fresh else "sampel berulang"
    if not good:
        doubt = "belum memenuhi syarat"
    elif fresh and not evidence.candidate_is_cheaper:
        doubt = "bukti biaya belum cukup untuk menyebut kandidat lebih murah"
    if doubt:
        right.streak, right.streak_for, right.streak_samples, right.streak_proof = 0, None, [], {}
        _log(state, at, evidence, "jendela_dicatat", f"{detail}, {doubt}{note}")
        return state
    right.streak += 1
    right.streak_for = evidence.candidate
    right.streak_proof = evidence.identity
    right.streak_samples = right.streak_samples + evidence.sample_ids
    if right.streak < WINDOWS_TO_DEMOTE:
        _log(state, at, evidence, "jendela_dicatat", f"{detail}, memenuhi syarat {right.streak}/{WINDOWS_TO_DEMOTE}{note}")
        return state
    state.rights[evidence.category] = Right(default=evidence.candidate, cooldown=1)
    _log(state, at, evidence, "demosi", f"{detail}, default menjadi {evidence.candidate}")
    return state


def grant_doubt(state: RoutingState, category: Category, grant: Grant, versions: dict[str, str]) -> str | None:
    if versions.get(grant.candidate) != grant.version:
        return f"versi atau tarif {grant.candidate} berubah, perlu bukti baru"
    if None in (grant.mode, grant.category, grant.comparator, grant.comparator_version, grant.evaluation_version):
        return f"bukti untuk {grant.candidate} tidak lengkap, perlu bukti baru"
    if (grant.mode, grant.category) != (state.mode, category):
        return f"bukti {grant.mode} untuk tugas {grant.category} tidak berlaku di sini"
    if versions.get(grant.comparator) != grant.comparator_version:
        return f"versi atau tarif pembanding {grant.comparator} berubah, perlu bukti baru"
    if grant.evaluation_version != EVALUATION_VERSION:
        return f"aturan evaluasi berubah dari {grant.evaluation_version} menjadi {EVALUATION_VERSION}"
    return None


def revoke_stale(state: RoutingState, versions: dict[str, str], at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    for category, right in state.rights.items():
        if right.grant and (detail := grant_doubt(state, category, right.grant, versions)):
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
            grants[category] = RouteGrant(
                candidate=right.grant.candidate, uses=right.grant.remaining, version=right.grant.version
            )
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


def give_back_grants(state: RoutingState, before: RoutingState, run_id: str, at: str) -> RoutingState:
    state = state.model_copy(deep=True)
    for category, right in before.rights.items():
        if right.grant and state.rights[category].grant is None:
            detail = f"{run_id} batal dibuat, {right.grant.remaining} keputusan {right.grant.candidate} dikembalikan"
            state.history.append(Change(at=at, trial_id=None, category=category, action="dikembalikan", detail=detail))
            state.rights[category].grant = right.grant
    return state


class RoutedProvider:
    def __init__(self, defaults: dict[Category, Gateway], premium: dict[Category, Gateway], ledger: Ledger):
        self.defaults = defaults
        self.premium = premium
        self.ledger = ledger
        self.revoked: dict[Category, str] = {}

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

