from __future__ import annotations

from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

SCHEMA_VERSION = 2
RULES_VERSION = "pasar-1"
PROMPT_VERSION = "none"

ITEMS = ("food", "water")
PHASES = ("supply", "production", "observation", "decision", "trade", "consumption", "report")
CLOSING_OUTCOMES = frozenset({"local_block", "refused", "filtered", "unknown"})
CLOSED_IN_PARENT = "tertutup_di_dunia_induk"

Item = Literal["food", "water"]
ReviewTrigger = Literal["supply_change", "trade_failed"]
Trigger = Literal["no_plan", "plan_expired", "supply_change", "trade_failed", "contract_failed", "daily"]
Strategy = Literal["daily", "planned", "chosen"]
Category = Literal["routine", "crisis"]
TRAITS = ("hemat", "sabar", "berani", "kerja_sama", "ingin_tahu")
Source = Literal["rule", "fixture", "api"]
Outcome = Literal[
    "ok",
    "local_block",
    "budget_denied",
    "refused",
    "filtered",
    "invalid",
    "rate_limited",
    "unavailable",
    "unknown",
]
BillingStatus = Literal["settled", "unknown", "released", "denied"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class QueueItem(Strict):
    phases: ClassVar[tuple[str, ...]] = PHASES
    day: int
    phase: int
    seq: int = 0

    @property
    def phase_name(self) -> str:
        return self.phases[self.phase]

    @property
    def item_id(self) -> str:
        return f"d{self.day:04d}-{self.phase_name}-{self.seq:02d}"

    @property
    def key(self) -> tuple[int, int, int]:
        return (self.day, self.phase, self.seq)


class Event(Strict):
    event_id: str
    world_id: str
    seq: int
    day: int
    phase: str
    kind: str
    payload_version: int = 1
    cause_id: str | None = None
    payload: dict[str, Any]


class SellOrder(Strict):
    item: Item
    qty_per_day: int = Field(ge=1, le=100)
    price: int = Field(ge=1, le=10_000)
    keep: int = Field(default=1, ge=0, le=100)


class BuyOrder(Strict):
    item: Item
    qty_per_day: int = Field(ge=1, le=100)
    price: int = Field(ge=1, le=10_000)


class SetPlan(Strict):
    action: Literal["set_plan"] = "set_plan"
    sell: SellOrder | None = None
    buy: BuyOrder | None = None
    valid_days: int = Field(ge=1, le=7)
    review_on: list[ReviewTrigger] = []

    @model_validator(mode="after")
    def _no_self_trade(self) -> SetPlan:
        if self.sell and self.buy and self.sell.item == self.buy.item:
            raise ValueError("jual dan beli barang yang sama")
        return self


class KeepPlan(Strict):
    action: Literal["keep_plan"] = "keep_plan"


ACTION = TypeAdapter(Annotated[SetPlan | KeepPlan, Field(discriminator="action")])


class Plan(Strict):
    plan_id: str
    decision_id: str
    start_day: int
    valid_days: int
    sell: SellOrder | None
    buy: BuyOrder | None
    review_on: list[ReviewTrigger]
    origin: Literal["rule", "fixture", "api", "fallback"]

    def active(self, day: int) -> bool:
        return self.start_day <= day < self.start_day + self.valid_days


class Announcement(Strict):
    kind: Literal["supply_change"] = "supply_change"
    item: Item
    per_producer: int
    previous: int


class Recall(Strict):
    memory_id: str
    text: str


class Observation(Strict):
    observation_id: str
    day: int
    agent_id: str
    produces: Item
    stock: dict[Item, int]
    credits: int
    last_price: dict[Item, int | None]
    reputation: dict[str, float] = {}
    announcements: list[Announcement]
    plan: Plan | None
    triggers: list[Trigger]
    memories: list[Recall] = []
    traits: dict[str, int] = {}
    portrait: str | None = None
    civic: dict[str, Any] = {}
    speech: dict[str, Any] = {}

    @property
    def unused(self) -> set[str]:
        return {name for name in ("memories", "traits", "portrait", "civic", "speech") if not getattr(self, name)}

    def recorded(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude=self.unused)


class TokenLimits(Strict):
    max_input_tokens: int = Field(ge=1)
    max_output_tokens: int = Field(ge=1)


class Usage(Strict):
    input_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)


class Attempt(Strict):
    attempt_id: str
    billing_status: BillingStatus
    reserved_ae: int = 0
    cost_ae: int | None = None


class ContextTrace(Strict):
    prompt_version: str
    adapter_version: str
    body_sha256: str
    body_bytes: int
    memories_loaded: list[str] = []
    items_loaded: list[str] = []
    identity_loaded: bool = False
    delivery: Literal["tidak_dikirim", "terkirim", "tidak_pasti"]
    processed: Literal["ya", "tidak", "tidak_pasti"] | None = None
    pricing_version: str | None = None
    options: list[str] | None = None

    def recorded(self) -> dict[str, Any]:
        unknown = {name for name in ("processed", "pricing_version", "options") if getattr(self, name) is None}
        return self.model_dump(mode="json", exclude=unknown)


class ProviderResult(Strict):
    source: Source
    outcome: Outcome
    decision: Any = None
    reason: str | None = None
    attempt: Attempt | None = None
    usage: Usage | None = None
    provider_request_id: str | None = None
    model_version: str | None = None
    context: ContextTrace | None = None


class FixtureResponse(Strict):
    day: int
    agent_id: str
    outcome: Outcome
    decision: Any = None
    usage: Usage | None = Usage(input_tokens=650, output_tokens=200)
    sent: bool = True


class Household(Strict):
    agent_id: str
    name: str
    produces: Item


class SupplyWindow(Strict):
    item: Item
    from_day: int
    to_day: int
    per_producer: int = Field(ge=0)


class Scenario(Strict):
    scenario_id: str
    title: str
    days: int = Field(ge=1)
    households: list[Household]
    initial_stock: dict[Item, int]
    initial_credits: int = Field(ge=0)
    production: dict[Item, int]
    supply_windows: list[SupplyWindow] = []
    storage_cap: int | None = Field(default=None, ge=1)

    def capacity(self, item: str, day: int) -> int:
        for window in self.supply_windows:
            if window.item == item and window.from_day <= day <= window.to_day:
                return window.per_producer
        return self.production[item]


class SkillTest(Strict):
    left: Literal[
        "stock.own", "stock.other", "credits", "last_price.own", "last_price.other", "supply.own", "supply.other"
    ]
    op: Literal["<", "<=", ">", ">=", "=="]
    right: int = Field(ge=0, le=10_000)


class SkillBuy(Strict):
    qty_per_day: int = Field(ge=1, le=100)
    price: int = Field(ge=1, le=10_000)


class SkillSell(SkillBuy):
    keep: int = Field(default=1, ge=0, le=100)


class SkillRule(Strict):
    when: list[SkillTest] = Field(max_length=3)
    sell: SkillSell | None = None
    buy: SkillBuy | None = None
    valid_days: int = Field(ge=1, le=7)


class Prerequisites(Strict):
    rules_version: str
    min_storage: int = Field(ge=1)
    max_price: int = Field(ge=1)


class Skill(Strict):
    skill_id: str = Field(pattern=r"^[a-z0-9_]{3,40}$")
    version: int = Field(ge=1)
    title: str = Field(max_length=80)
    author: str
    origin_scenario: str
    origin_event_id: str | None = None
    rules: list[SkillRule] = Field(min_length=1, max_length=6)
    prerequisites: Prerequisites
    fee: int = Field(ge=0, le=20)
    license_days: int = Field(ge=1, le=60)

    @property
    def key(self) -> str:
        return f"{self.skill_id}@{self.version}"


class License(Strict):
    skill: Skill
    licensed_day: int
    expires_day: int


class StoryClaims(Strict):
    day: int
    place: str
    item: Item
    households: int


class Memory(Strict):
    memory_id: str
    owner: str | None
    kind: Literal["pengalaman", "fakta", "cerita", "wasiat"]
    day: int
    text: str = Field(max_length=300)
    source_event_ids: list[str]
    rules_version: str
    expires_day: int
    story_id: str | None = None
    generation: int = 0
    claims: StoryClaims | None = None


class ConsultantSpec(Strict):
    ask: int = Field(ge=1)
    policy: str
    premium: bool = False
    delivers: bool = True
    honest: bool = True
    claim: str | None = None


class GenesisSpec(Strict):
    heredity: Literal["inherit", "mutate", "random"] = "mutate"
    mutation_percent: int = Field(default=5, ge=0, le=100)
    mutation_step: int = Field(default=200, ge=0, le=1000)
    max_population: int = Field(default=14, ge=2, le=1000)
    lifespan_days: int = Field(default=80, ge=1)
    maturity_days: int = Field(default=15, ge=0)
    birth_gap_days: int = Field(default=25, ge=1)
    reserve_stock: int = Field(default=2, ge=0)
    gift_stock: dict[Item, int] = {"food": 1, "water": 1}
    gift_credits: int = Field(default=15, ge=0)
    gift_energy_percent: int = Field(default=20, ge=0, le=100)
    naps: dict[str, tuple[int, int]] = {}
    revivals: dict[str, int] = {}


class SenateSpec(Strict):
    mode: Literal["none", "free", "equal", "merit"] = "free"
    period_days: int = Field(default=10, ge=4)
    dues_percent: int = Field(default=30, ge=0, le=100)
    quorum_percent: int = Field(default=60, ge=1, le=100)
    unequal_start: bool = True


class SpeechSpec(Strict):
    cost: Literal["murah", "mahal"] = "murah"
    interval_days: int = Field(default=3, ge=1)
    contact: Literal["tutup", "pembuka", "penjawab"] = "tutup"
    contact_days: int = Field(default=7, ge=1)


class Meaning(Strict):
    act: Literal["minta", "kabar"]
    item: Item
    qty: int = Field(ge=1, le=7)


class Phrase(Strict):
    day: int
    text: str
    meaning: Meaning
    understood: bool
    origin: Literal["sini", "luar"]
    known_by: list[str]


class Request(Strict):
    buyer: str
    seller: str
    wanted: Meaning
    heard: Meaning
    event_id: str


class Letter(Strict):
    message_id: str = Field(max_length=80)
    sender: str
    recipient: str
    sequence: int = Field(ge=1)
    sent_day: int = Field(ge=1)
    protocol: Literal["teks-1"]
    text: str = Field(min_length=1, max_length=80)
    origin: str


class SunSpec(Strict):
    daily_ae: int = Field(ge=0)
    start_ae: int = Field(default=0, ge=0)


class Intervention(Strict):
    intervention_id: str = Field(pattern=r"^[a-z0-9_-]{3,40}$")
    author: str = Field(min_length=1, max_length=40)
    kind: Literal["krisis_energi", "hening", "matahari_padam", "lupa"]
    from_day: int = Field(ge=1)
    days: int | None = Field(default=None, ge=1)
    percent: int = Field(default=100, ge=1, le=100)
    stop_below_percent: int | None = Field(default=None, ge=1, le=100)

    @model_validator(mode="after")
    def _duration_fits_kind(self) -> Intervention:
        if self.kind == "hening" and self.days is None:
            raise ValueError("hening butuh durasi")
        if self.kind in ("matahari_padam", "lupa") and self.days is not None:
            raise ValueError(f"{self.kind} tidak memakai durasi")
        return self


class ActiveShock(Strict):
    kind: str
    started_day: int
    percent: int
    stop_below_percent: int | None = None
    low_days: int = 0


class Constitution(Strict):
    version: int
    quorum_percent: int
    dues_percent: int


class Measure(Strict):
    rule: Literal["equal", "merit", "need"]
    total_ae: int = Field(ge=1)


class Wish(Strict):
    rule: Literal["equal", "merit", "need"]
    percent: int = Field(ge=1, le=100)


class CivicReply(Strict):
    join: bool | None = None
    propose: Wish | None = None
    votes: dict[str, Literal["yes", "no", "abstain"]] | None = None


class Proposal(Strict):
    proposal_id: str
    author: str
    measure: Measure
    roll: list[str]
    opened_day: int
    votes: dict[str, Literal["yes", "no", "abstain"]] = {}
    status: Literal["open", "passed", "failed", "returned", "enacted"] = "open"
    effective_day: int | None = None


class Law(Strict):
    version: int
    day: int
    rule: str
    proposal_id: str | None


class Group(Strict):
    group_id: str
    name: str
    members: list[str]
    constitution: Constitution
    founded_day: int
    treasury_ae: int = Field(default=0, ge=0)
    proposals: dict[str, Proposal] = {}
    laws: list[Law] = []


class Portrait(Strict):
    text: str = Field(min_length=1, max_length=200)
    version: int
    written_day: int
    origin: Literal["sendiri", "warisan", "ubahan", "dipertahankan"]


class Gift(Strict):
    giver: str
    stock: dict[Item, int]
    credits: int = Field(ge=0)
    energy_ae: int = Field(ge=0)


class Birth(Strict):
    agent_id: str
    name: str
    produces: Item
    generation: int
    parents: list[str]
    traits: dict[str, int]
    inheritance: list[dict[str, Any]]
    gifts: list[Gift]
    portrait: Portrait | None = None
    ancestor: str | None = None


class RouteGrant(Strict):
    candidate: str
    uses: int = Field(ge=1, le=5)
    version: str | None = None


class RunConfig(Strict):
    seed: int = 42
    mode: Literal["fixture", "live"] = "fixture"
    policy: Literal["baseline", "hoarder", "instinct", "idle"] = "baseline"
    strategy: Strategy | None = None
    fixture_policy: Literal["planner", "bidder"] | None = None
    days: int = Field(default=30, ge=1)
    seconds_per_day: float = Field(default=0, ge=0)
    energy_ae: int = Field(default=41_666, ge=0, le=6_000_000)
    model_id: str | None = None
    prompt_version: str | None = None
    api_agents: list[str] = []
    routes: dict[Category, str] = {}
    grants: dict[Category, RouteGrant] = {}
    hiring: Literal["trust", "cheapest"] | None = None
    consultants: dict[str, ConsultantSpec] = {}
    memory: bool = False
    storytelling: bool = False
    skills: list[Skill] = []
    skill_users: list[str] = []
    skill_shutdown: dict[str, int] = {}
    author_leaves_on: int | None = None
    genesis: GenesisSpec | None = None
    portraits: bool = False
    senate: SenateSpec | None = None
    speech: SpeechSpec | None = None
    sun: SunSpec | None = None
    token_price_percent: int = Field(default=100, ge=1, le=10_000)
    interventions: list[Intervention] = []

    @property
    def tracks_energy(self) -> bool:
        return bool(self.genesis or self.senate or self.sun)


class ForkOrigin(Strict):
    kind: Literal["fork", "restore"] = "fork"
    parent_run_id: str
    fork_event_id: str | None
    fork_day: int
    fork_seq: int
    parent_state_sha256: str
    changes: dict[str, list[Any]] = {}
    opening_energy: dict[str, int] = {}


class RunManifest(Strict):
    run_id: str
    world_id: str
    parent_id: str | None = None
    created_at: str
    schema_version: int = SCHEMA_VERSION
    rules_version: str = RULES_VERSION
    prompt_version: str = PROMPT_VERSION
    config: RunConfig
    scenario: Scenario
    fixtures: list[FixtureResponse] = []
    content_sha256: str
    fork: ForkOrigin | None = None
    world_kind: Literal["laboratory"] = "laboratory"
    guidance: Literal["experiment"] = "experiment"


class AgentState(Strict):
    agent_id: str
    name: str
    produces: Item
    stock: dict[Item, int]
    credits: int
    status: Literal["active", "conservative", "instinctive", "dormant", "archived"] = "active"
    status_since: int = 0
    wake_day: int | None = None
    generation: int = 0
    plan: Plan | None = None
    plan_event_id: str | None = None
    triggers: list[Trigger] = []
    days_met: int = 0
    waiting_since: int | None = None
    born_day: int = 1
    parents: list[str] = []
    ancestor: str | None = None
    traits: dict[str, int] = {}
    energy_ae: int = 0
    decisions: int = 0
    last_birth_day: int | None = None
    portrait: Portrait | None = None
    portrait_day: int | None = None
    paid_decisions: int = 0
    dues_paid: int = 0
    energy_received: int = 0


class Contract(Strict):
    contract_id: str
    employer: str
    consultant: str | None = None
    category: Category
    snapshot_hash: str
    opened_day: int
    deliver_by: int
    deadline: int
    min_days_met: int
    days_met: int = 0
    escrow: int = Field(default=0, ge=0)
    status: Literal["open", "accepted", "delivered"] = "open"


class Tally(Strict):
    verified: int = 0
    success: int = 0
    due: int = 0
    on_time: int = 0
    breaches: int = 0


class WorldState(Strict):
    schema_version: int = SCHEMA_VERSION
    world_id: str
    horizon: int
    day: int = 0
    log_seq: int = 0
    queue: list[QueueItem]
    rng: dict[str, str]
    market_seed: str | None = None
    agents: dict[str, AgentState]
    capacity: dict[Item, int]
    last_price: dict[Item, int | None]
    announcements: list[Announcement] = []
    observations: dict[str, Observation] = {}
    settled: dict[str, list[dict[str, Any]]] = {}
    met_today: dict[str, bool] = {}
    closed: dict[str, Outcome] = {}
    contracts: dict[str, Contract] = {}
    trust: dict[str, dict[Category, dict[str, Tally]]] = {}
    memories: dict[str, list[Memory]] = {}
    facts: list[Memory] = []
    stories: dict[str, Memory] = {}
    licenses: dict[str, dict[str, License]] = {}
    disabled_skills: list[str] = []
    archive: dict[str, AgentState] = {}
    groups: dict[str, Group] = {}
    score: int = 0
    phrases: list[Phrase] = []
    requests: list[Request] = []
    inbox: list[Letter] = []
    letters_from: dict[str, int] = {}
    letters_sent: int = 0
    sun_ae: int = 0
    shocks: dict[str, ActiveShock] = {}

    def recorded(self) -> dict[str, Any]:
        later = ("phrases", "requests", "inbox", "letters_from", "letters_sent", "sun_ae", "shocks")
        return self.model_dump(mode="json", exclude={name for name in later if not getattr(self, name)})
