from __future__ import annotations

import csv
import hashlib
import json
import os
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from .aether import FIXTURE_CAP_AE, FIXTURE_CYCLE, Ledger
from .agents import POLICIES, InvalidAction, parse_action
from .clock import Clock
from .cortex import Cortex, decision_id_for
from .gateway import Gateway, Identity
from .live import POOLS, LiveAccess, LiveNotReady, ensure_live_cycle, verify_price
from .models import Category, Observation, ProviderResult, RunManifest, Strict
from .pricing import PriceVersion, load_catalog
from .prompts import PROMPT_VERSION, PROMPT_VERSIONS
from .providers.cosmosin import CosmosinTransport
from .providers.fixture import FIXTURE_PRICE, PREMIUM_FIXTURE_PRICE, PolicyTransport
from .routing import (
    MIN_GAIN_PERCENT,
    MIN_PAIRS,
    RULE,
    Evidence,
    RoutingState,
    classify_failure,
    consider_promotion,
    give_back_grants,
    hand_over_grants,
    review_window,
    revoke_stale,
)
from .runs import open_store
from .shadow import Sample, Score, collect_samples, rollout, state_at_decision
from .store import RunStore

PANEL = ("baseline", "planner", "bidder")
FIXTURE_PREFIX = "contoh:"
FIXTURE_PRICES = {"idle": FIXTURE_PRICE, "baseline": FIXTURE_PRICE, "planner": FIXTURE_PRICE, "bidder": PREMIUM_FIXTURE_PRICE}
WINDOWS = 2


class TrialPostponed(RuntimeError):
    pass


class Candidate(Strict):
    name: str
    kind: Literal["rule", "fixture", "model"]
    model_id: str | None = None
    prompt_version: str | None = None

    @classmethod
    def parse(cls, text: str) -> Candidate:
        if text == RULE:
            return cls(name=RULE, kind="rule")
        if text.startswith(FIXTURE_PREFIX):
            policy = text.removeprefix(FIXTURE_PREFIX)
            if policy not in FIXTURE_PRICES:
                raise ValueError(f"kebijakan contoh {policy} tidak dikenal")
            return cls(name=text, kind="fixture", model_id=policy)
        model_id, _, prompt = text.partition("@")
        prompt = prompt or PROMPT_VERSION
        if model_id not in load_catalog() or prompt not in PROMPT_VERSIONS:
            raise ValueError(f"model atau prompt {text} tidak dikenal")
        return cls(name=f"{model_id}@{prompt}", kind="model", model_id=model_id, prompt_version=prompt)

    @property
    def price(self) -> PriceVersion | None:
        if self.kind == "rule":
            return None
        return FIXTURE_PRICES[self.model_id] if self.kind == "fixture" else load_catalog()[self.model_id]

    @property
    def version(self) -> str:
        if self.kind == "rule":
            return "baseline"
        return f"{self.price.pricing_version}+{self.prompt_version or 'tanpa-prompt'}"

    @property
    def rank(self) -> Decimal:
        return Decimal(0) if self.kind == "rule" else self.price.input_per_mtok + self.price.output_per_mtok


def current_versions(state: RoutingState) -> dict[str, str]:
    names = {right.default for right in state.rights.values()}
    for right in state.rights.values():
        names |= {n for n in (right.grant.candidate, right.grant.comparator) if n} if right.grant else set()
    found = {}
    for name in names:
        try:
            found[name] = Candidate.parse(name).version
        except ValueError:
            continue
    return found


@contextmanager
def locked_state(path: Path, seconds: float = 10) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock, ends = path.with_suffix(".lock"), time.monotonic() + seconds
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            if time.monotonic() > ends:
                raise TrialPostponed(f"{path.name} sedang dipakai proses lain. Bila tidak ada, hapus {lock}") from None
            time.sleep(0.05)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def claim_rights(path: Path, mode: Literal["fixture", "live"], run_id: str, at: str) -> tuple[RoutingState, RoutingState]:
    with locked_state(path):
        checked = revoke_stale(load_state(path, mode), current_versions(load_state(path, mode)), at)
        save_state(path, hand_over_grants(checked, run_id, at))
    return checked, load_state(path, mode)


def return_rights(path: Path, mode: Literal["fixture", "live"], claimed: RoutingState, run_id: str, at: str) -> None:
    with locked_state(path):
        save_state(path, give_back_grants(load_state(path, mode), claimed, run_id, at))


class TrialDesign(Strict):
    trial_id: str
    created_at: str
    mode: Literal["fixture", "live"]
    source: str
    category: Category
    comparator: Candidate
    candidate: Candidate
    pairs_per_window: int
    cap_ae: int
    paid_calls_allowed: bool

    @property
    def upward(self) -> bool:
        return self.candidate.rank > self.comparator.rank


class Answer(Strict):
    origin: Literal["aturan", "rekaman", "baru"]
    outcome: str
    reason: str | None
    valid: bool
    cost_ae: int
    settled: bool = True
    result: ProviderResult | None


def create_trial(
    root: Path,
    source: Path,
    category: Category,
    comparator: str,
    candidate: str,
    clock: Clock,
    pairs: int = MIN_PAIRS,
    cap_ae: int = 0,
    allow_paid: bool = False,
) -> tuple[Path, TrialDesign]:
    sides = Candidate.parse(comparator), Candidate.parse(candidate)
    if sides[0].name == sides[1].name:
        raise ValueError("pembanding dan kandidat harus berbeda")
    mode = "fixture" if any(c.kind == "fixture" for c in sides) else "live"
    now = clock.utcnow()
    design = TrialDesign(
        trial_id=f"trial-{now:%Y%m%dT%H%M%S%f}-{category}-{mode}",
        created_at=now.isoformat(),
        mode=mode,
        source=source.as_posix(),
        category=category,
        comparator=sides[0],
        candidate=sides[1],
        pairs_per_window=pairs,
        cap_ae=cap_ae or FIXTURE_CAP_AE // 10,
        paid_calls_allowed=allow_paid,
    )
    path = root / design.trial_id
    path.mkdir(parents=True)
    (path / "trial.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


REASONS = (
    "mode_berbeda",
    "sumber_berbeda",
    "metadata_hilang",
    "tidak_terbukti_diproses",
    "model_berbeda",
    "prompt_berbeda",
    "tarif_berbeda",
    "konteks_berbeda",
)


def _mismatch(
    side: Candidate, mode: str, manifest: RunManifest, source: str, result: ProviderResult | None, obs: Observation
) -> str | None:
    if manifest.config.mode != mode:
        return "mode_berbeda"
    if source != "api" or (result and result.source != "api"):
        return "sumber_berbeda"
    context = result.context if result else None
    if context is None or context.processed is None:
        return "metadata_hilang"
    if (context.delivery, context.processed) != ("terkirim", "ya"):
        return "tidak_terbukti_diproses"
    if result.model_version is None or context.pricing_version is None:
        return "metadata_hilang"
    if result.model_version != side.model_id:
        return "model_berbeda"
    if context.prompt_version != side.prompt_version:
        return "prompt_berbeda"
    if context.pricing_version != side.price.pricing_version:
        return "tarif_berbeda"
    body = CosmosinTransport(None, side.price, manifest.scenario, None, side.prompt_version).body(obs)
    return None if hashlib.sha256(body).hexdigest() == context.body_sha256 else "konteks_berbeda"


def recordings(
    design: TrialDesign, store: RunStore, obs: Observation
) -> tuple[dict[str, ProviderResult], str | None]:
    sides = [side for side in (design.comparator, design.candidate) if side.kind == "model"]
    manifest, entry = store.manifest(), store.journal_entry(decision_id_for(obs))
    if not sides or entry is None or (entry[0] != "api" and manifest.config.mode != "live"):
        return {}, None
    source, result = entry
    found = {side.name: _mismatch(side, design.mode, manifest, source, result, obs) for side in sides}
    if matched := {name: result for name, doubt in found.items() if doubt is None}:
        return matched, None
    return {}, max(found.values(), key=REASONS.index)


class _Desk:
    def __init__(self, path: Path, design: TrialDesign, clock: Clock, access: LiveAccess | None):
        self.design = design
        self.clock = clock
        self.access = access
        (path / "runs").mkdir(exist_ok=True)
        self.journal = RunStore(path / "runs" / "answers.sqlite", clock)
        self.ledger: Ledger | None = None
        self._ledger_path = path / "runs" / "billing-fixture.sqlite"
        self._cortexes: dict[str, Cortex] = {}

    def close(self) -> None:
        self.journal.close()
        if self.ledger:
            self.ledger.close()

    def _open_ledger(self) -> Ledger:
        if self.ledger:
            return self.ledger
        trial, cap = self.design.trial_id, self.design.cap_ae
        if self.design.mode == "live":
            ledger = Ledger(self.access.ledger_path, "live", self.clock)
            cycle = ensure_live_cycle(self.access, ledger, self.clock)
        else:
            ledger, cycle = Ledger(self._ledger_path, "fixture", self.clock), FIXTURE_CYCLE
            ledger.open_cycle(cycle, self.clock.utcnow(), 36_500, FIXTURE_CAP_AE)
            for pool, percent in POOLS:
                ledger.allocate(cycle, "pool", pool, FIXTURE_CAP_AE * percent // 100)
        ledger.allocate(cycle, "world", trial, cap)
        ledger.allocate(cycle, "run", trial, cap, parent=trial)
        for side in (self.design.comparator, self.design.candidate):
            ledger.allocate(cycle, "agent", f"{trial}/{side.name}", cap // 2, parent=trial)
        self.ledger = ledger
        return ledger

    def _cortex(self, side: Candidate, sample: Sample, store: RunStore) -> Cortex:
        key = f"{side.name}|{store.manifest().scenario.scenario_id}"
        if key not in self._cortexes:
            if side.kind == "fixture":
                transport = PolicyTransport(POLICIES[side.model_id], side.price)
            else:
                if not self.design.paid_calls_allowed or self.access is None:
                    raise TrialPostponed(f"{side.name} butuh panggilan berbayar yang belum diizinkan")
                verify_price(self.access.client, side.price)
                scenario = store.manifest().scenario
                agents = [h.agent_id for h in scenario.households]
                transport = CosmosinTransport(self.access.client, side.price, scenario, agents, side.prompt_version)
            identity = Identity(self.design.trial_id, self.design.trial_id)
            gateway = Gateway(transport, self._open_ledger(), identity, "research", side.name, side.name)
            self._cortexes[key] = Cortex(RULE, POLICIES["baseline"], gateway, self.journal)
        return self._cortexes[key]

    def ask(self, side: Candidate, sample: Sample, store: RunStore, obs: Observation) -> Answer:
        if side.kind == "rule":
            return Answer(origin="aturan", outcome="ok", reason=None, valid=True, cost_ae=0, result=None)
        recorded, doubt = recordings(self.design, store, obs)
        if side.kind == "model" and doubt:
            return Answer(
                origin="rekaman", outcome="rekaman_tidak_cocok", reason=doubt, valid=False, cost_ae=0, result=None
            )
        if side.name in recorded:
            result, origin = recorded[side.name], "rekaman"
        else:
            question = f"{sample.sample_id}|{side.name}"
            result, origin = self._cortex(side, sample, store).ask(question, obs), "baru"
        if result is None:
            raise LookupError(f"rekaman {sample.sample_id} tidak lengkap")
        if result.outcome == "budget_denied":
            raise TrialPostponed(f"jatah riset tidak cukup: {result.reason}")
        outcome, reason, valid = result.outcome, result.reason, False
        if outcome == "ok":
            try:
                parse_action(result.decision, obs)
                valid = True
            except InvalidAction as error:
                outcome, reason = "invalid", str(error)
        cost = (result.attempt.cost_ae or 0) if result.attempt else 0
        settled = result.attempt is None or result.attempt.cost_ae is not None
        return Answer(
            origin=origin, outcome=outcome, reason=reason, valid=valid, cost_ae=cost, settled=settled, result=result
        )


def benchmark(store: RunStore, sample: Sample, obs: Observation) -> int:
    decision_id = decision_id_for(obs)
    scores = [rollout(store, sample, decision_id, None)]
    for name in PANEL[1:]:
        body = POLICIES[name](obs).model_dump_json()
        scores.append(rollout(store, sample, decision_id, ProviderResult(source="fixture", outcome="ok", decision=body)))
    return max(s.days_met for s in scores)


def _side(prefix: str, answer: Answer | None, score: Score | None, target: int) -> dict[str, Any]:
    return {
        f"{prefix}_origin": answer.origin if answer else None,
        f"{prefix}_outcome": answer.outcome if answer else "dibatalkan",
        f"{prefix}_days_met": score.days_met if score else None,
        f"{prefix}_success": score.days_met >= target if score else None,
        f"{prefix}_worst_stock": score.worst_stock if score else None,
        f"{prefix}_city_days": score.city_days_met if score else None,
        f"{prefix}_cost_ae": answer.cost_ae if answer else 0,
        f"{prefix}_settled": answer.settled if answer else True,
    }


def _pair(desk: _Desk, runs: Path, sample: Sample, window: int) -> dict[str, Any]:
    design = desk.design
    store = open_store(runs / sample.run, desk.clock)
    try:
        obs = state_at_decision(store, sample.day).observations[sample.agent_id]
        target = benchmark(store, sample, obs)
        answers, scores, dropped = [], [], None
        for side in (design.comparator, design.candidate):
            if dropped:
                answers.append(None)
                scores.append(None)
                continue
            answer = desk.ask(side, sample, store, obs)
            answers.append(answer)
            score = rollout(store, sample, decision_id_for(obs), answer.result) if answer.valid else None
            scores.append(score)
            if not answer.valid:
                dropped = answer.outcome
        causes = [
            classify_failure(a.outcome, a.reason, bool(s and s.days_met >= target)) if a and a.result else None
            for a, s in zip(answers, scores, strict=True)
        ]
        return {
            "window": window,
            "sample_id": sample.sample_id,
            "benchmark_days": target,
            "dropped": dropped,
            **_side("comparator", answers[0], scores[0], target),
            "comparator_cause": causes[0],
            **_side("candidate", answers[1], scores[1], target),
            "candidate_cause": causes[1],
        }
    finally:
        store.close()


def _evidence(design: TrialDesign, window: int, rows: list[dict[str, Any]]) -> Evidence:
    whole = [r for r in rows if r["dropped"] is None]
    return Evidence(
        trial_id=design.trial_id,
        mode=design.mode,
        category=design.category,
        window=window,
        comparator=design.comparator.name,
        candidate=design.candidate.name,
        versions={side.name: side.version for side in (design.comparator, design.candidate)},
        sample_ids=[r["sample_id"] for r in rows],
        complete=len(whole),
        dropped=dict(Counter(r["dropped"] for r in rows if r["dropped"])),
        comparator_success=sum(r["comparator_success"] for r in whole),
        candidate_success=sum(r["candidate_success"] for r in whole),
        comparator_cost_ae=sum(r["comparator_cost_ae"] for r in rows),
        candidate_cost_ae=sum(r["candidate_cost_ae"] for r in rows),
        comparator_unsettled=sum(not r["comparator_settled"] for r in rows),
        candidate_unsettled=sum(not r["candidate_settled"] for r in rows),
    )


def survey(design: TrialDesign, clock: Clock) -> list[tuple[Sample, int, str | None]]:
    runs, found = Path(design.source) / "runs", []
    if "model" not in (design.comparator.kind, design.candidate.kind):
        return [(sample, 3, None) for sample in collect_samples(runs, design.category, clock)]
    for sample in collect_samples(runs, design.category, clock):
        store = open_store(runs / sample.run, clock)
        try:
            obs = state_at_decision(store, sample.day).observations[sample.agent_id]
            recorded, doubt = recordings(design, store, obs)
        finally:
            store.close()
        free = [side.kind != "model" or side.name in recorded for side in (design.comparator, design.candidate)]
        found.append((sample, 2 * free[0] + free[1], doubt))
    return found


def _best(found: list[tuple[Sample, int, str | None]]) -> tuple[list[Sample], int]:
    best = max((rank for _, rank, doubt in found if doubt is None), default=0)
    return [sample for sample, rank, doubt in found if doubt is None and rank == best], best


def eligible_samples(design: TrialDesign, clock: Clock) -> tuple[list[Sample], int]:
    return _best(survey(design, clock))


def free_headroom(design: TrialDesign, samples: list[Sample], clock: Clock) -> float | None:
    side = design.comparator
    runs = Path(design.source) / "runs"
    wins = []
    for sample in samples:
        store = open_store(runs / sample.run, clock)
        try:
            obs = state_at_decision(store, sample.day).observations[sample.agent_id]
            result = None if side.kind == "rule" else recordings(design, store, obs)[0].get(side.name)
            if side.kind == "fixture" or (side.kind == "model" and result is None):
                return None
            score = rollout(store, sample, decision_id_for(obs), result)
            wins.append(score.days_met >= benchmark(store, sample, obs))
        finally:
            store.close()
    return 100 - 100 * sum(wins) / len(wins) if wins else None


def run_trial(
    path: Path, clock: Clock, state: RoutingState, access: LiveAccess | None = None
) -> tuple[list[Evidence], RoutingState, list[dict[str, Any]]]:
    design = TrialDesign.model_validate_json((path / "trial.json").read_text(encoding="utf-8"))
    if design.mode != state.mode:
        raise ValueError(f"uji {design.mode} tidak boleh mengubah hak {state.mode}")
    if design.paid_calls_allowed and design.mode == "live" and access is None:
        raise LiveNotReady("uji berbayar butuh akses live")
    size = design.pairs_per_window
    found = survey(design, clock)
    samples, free = _best(found)
    excluded = {sample.sample_id: doubt for sample, _, doubt in found if doubt}
    if excluded:
        text = json.dumps(excluded, indent=2, sort_keys=True) + "\n"
        (path / "excluded.json").write_text(text, encoding="utf-8", newline="\n")
    needed = samples[: size * WINDOWS]
    if len(needed) < size * WINDOWS:
        why = f". Dikeluarkan: {_reasons(excluded)}" if excluded else ""
        raise TrialPostponed(f"hanya {len(needed)} sampel layak dari {size * WINDOWS}{why}")
    if design.upward:
        room = free_headroom(design, needed, clock)
        if room is not None and room < MIN_GAIN_PERCENT:
            raise TrialPostponed(
                f"ruang perbaikan hanya {room:.0f} poin, promosi butuh {MIN_GAIN_PERCENT}. Tidak ada panggilan dikirim"
            )
    if free < 3 and not design.paid_calls_allowed:
        raise TrialPostponed("ada kandidat tanpa rekaman, butuh --allow-paid untuk panggilan baru")
    desk = _Desk(path, design, clock, access)
    runs = Path(design.source) / "runs"
    rows, evidence = [], []
    spare = iter(samples[size * WINDOWS :])
    try:
        for window in range(1, WINDOWS + 1):
            batch = needed[(window - 1) * size : window * size]
            mine = [_pair(desk, runs, sample, window) for sample in batch]
            for _ in range(size // 2):
                if sum(r["dropped"] is None for r in mine) >= size or (extra := next(spare, None)) is None:
                    break
                mine.append(_pair(desk, runs, extra, window))
            rows += mine
            evidence.append(_evidence(design, window, mine))
    finally:
        desk.close()
    now = clock.utcnow().isoformat()
    if design.upward:
        state = consider_promotion(state, evidence[0], evidence[1], now)
    else:
        for e in evidence:
            state = review_window(state, e, now)
    _write(path, design, rows, evidence, state, excluded)
    return evidence, state, rows


def _reasons(excluded: dict[str, str]) -> str:
    return ", ".join(f"{reason} {count}" for reason, count in sorted(Counter(excluded.values()).items()))


def _write(
    path: Path,
    design: TrialDesign,
    rows: list[dict[str, Any]],
    evidence: list[Evidence],
    state: RoutingState,
    excluded: dict[str, str],
) -> None:
    with (path / "pairs.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (path / "card.md").write_text(render_card(design, rows, evidence, state, excluded), encoding="utf-8", newline="\n")


def render_card(
    design: TrialDesign,
    rows: list[dict[str, Any]],
    evidence: list[Evidence],
    state: RoutingState,
    excluded: dict[str, str],
) -> str:
    whole = [r for r in rows if r["dropped"] is None]
    origin = "fixture, bukan bukti mutu model" if design.mode == "fixture" else "keputusan model sungguhan"
    lines = [
        f"# Kartu kinerja {design.trial_id}",
        "",
        f"**Jenis tugas** — {design.category}. **Sumber** — {origin}, dari `{design.source}`.",
        "",
        "Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, "
        "selama tujuh hari.",
        "",
        "| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for prefix, side in (("comparator", design.comparator), ("candidate", design.candidate)):
        wins = sum(r[f"{prefix}_success"] for r in whole)
        cost = sum(r[f"{prefix}_cost_ae"] for r in rows)
        rate = f"{100 * wins / len(whole):.0f}%" if whole else "N/A"
        city = f"{sum(r[f'{prefix}_city_days'] for r in whole) / len(whole):.2f}" if whole else "N/A"
        per_win = f"{cost / wins:.0f}" if wins else "N/A"
        lines.append(f"| {side.name} | {side.version} | {len(whole)} | {rate} | {cost} | {per_win} | {city} |")
    lines += ["", "| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |", "|---|---:|---:|---:|---:|---|"]
    for e in evidence:
        dropped = ", ".join(f"{k} {v}" for k, v in e.dropped.items()) or "tidak ada"
        lines.append(
            f"| {e.window} | {e.complete} | {e.comparator_percent:.0f}% | {e.candidate_percent:.0f}% | "
            f"{e.gain:+.0f} poin | {dropped} |"
        )
    if excluded:
        lines += ["", f"**Dikeluarkan sebelum penilaian** — {_reasons(excluded)}. Tidak ada jawaban pengganti yang dibeli."]
    spent = {
        origin: sum(r[f"{p}_cost_ae"] for r in rows for p in ("comparator", "candidate") if r[f"{p}_origin"] == origin)
        for origin in ("baru", "rekaman")
    }
    lines += [
        "",
        f"**Pengeluaran** — {spent['baru']} Æ untuk panggilan baru. {spent['rekaman']} Æ adalah biaya rekaman lama yang "
        "dipakai sebagai pembanding dan tidak dibukukan lagi.",
        "",
    ]
    for prefix, side in (("comparator", design.comparator), ("candidate", design.candidate)):
        causes = Counter(r[f"{prefix}_cause"] for r in rows if r[f"{prefix}_cause"])
        if side.kind != "rule":
            listed = ", ".join(f"{k} {v}" for k, v in causes.most_common()) or "tidak ada"
            lines.append(f"**Penyebab gagal {side.name}** — {listed}.")
    lines += ["", "**Jejak hak**", ""]
    lines += [f"- {c.action}: {c.detail}" for c in state.history if c.trial_id == design.trial_id]
    lines += ["", "Ambang ini adalah aturan operasional pilot, bukan klaim statistik.", ""]
    return "\n".join(lines)


def load_state(path: Path, mode: Literal["fixture", "live"]) -> RoutingState:
    if not path.is_file():
        return RoutingState(mode=mode)
    return RoutingState.model_validate_json(path.read_text(encoding="utf-8"))


def save_state(path: Path, state: RoutingState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".baru")
    fresh.write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(fresh, path)
