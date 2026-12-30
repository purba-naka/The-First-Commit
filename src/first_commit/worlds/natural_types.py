from __future__ import annotations

from typing import Annotated, Any, ClassVar, Literal

from pydantic import AfterValidator, Field, TypeAdapter, ValidationInfo, field_validator, model_serializer
from pydantic_core import PydanticCustomError

from ..models import Outcome, QueueItem, Strict, Usage

NATURAL_RULES = "natural-3"
NATURAL_SCHEMA = 1
NATURAL_PHASES = ("open", "observe", "turns", "decide", "act", "close")
THINGS = ("water", "fiber")
PLACES = tuple(f"l{i}" for i in range(5))
CAPACITY = {"water": (6, 3, 5, 2, 4), "fiber": (4, 2, 5, 3, 6)}
BEINGS = tuple(f"a{i:02d}" for i in range(1, 11))
CARRY_LIMIT = 4
MARK_DAYS = 7
MAX_TEXT = 160
TEXT_LIMITS = {
    "natural-1": {"say": MAX_TEXT, "own": MAX_TEXT},
    "natural-2": {"say": MAX_TEXT, "own": 320},
    "natural-3": {"say": 240, "own": 320},
    "natural-4": {"say": 240, "own": 320},
    "natural-5": {"say": 240, "own": 320},
    "natural-6": {"say": 240, "own": 320},
}

KEEP_PLAN_RULES = frozenset({"natural-6"})

Thing = Literal["water", "fiber"]
ReviewEvent = Literal["message_received", "local_change"]
GoalStatus = Literal["active", "paused", "completed", "abandoned"]
ShortText = Annotated[str, Field(min_length=1, max_length=MAX_TEXT)]


def _within(kind: str) -> AfterValidator:
    def check(value: str, info: ValidationInfo) -> str:
        limit = (info.context or TEXT_LIMITS[NATURAL_RULES])[kind]
        if len(value) > limit:
            raise PydanticCustomError("string_too_long", "paling banyak {limit} karakter", {"limit": limit})
        return value

    return AfterValidator(check)


OwnText = Annotated[str, Field(min_length=1), _within("own")]
SayText = Annotated[str, Field(min_length=1), _within("say")]
Sources = Annotated[list[str], Field(max_length=5)]


class Observe(Strict):
    kind: Literal["observe"]


class NoOp(Strict):
    kind: Literal["no_op"]


class Move(Strict):
    kind: Literal["move"]
    direction: int
    steps: int = Field(ge=1, le=2)

    @field_validator("direction")
    @classmethod
    def _around_the_ring(cls, value: int) -> int:
        if value not in (-1, 1):
            raise ValueError("arah harus -1 atau 1")
        return value


class Take(Strict):
    kind: Literal["take"]
    item: Thing


class Drop(Strict):
    kind: Literal["drop"]
    item: Thing


class LeaveMark(Strict):
    kind: Literal["leave_mark"]
    text: ShortText


class Say(Strict):
    kind: Literal["say"]
    target_id: str = Field(max_length=10)
    text: SayText


class Rest(Strict):
    kind: Literal["rest"]
    days: int = Field(ge=1, le=7)


Step = Annotated[Observe | Move | Take | Drop | NoOp, Field(discriminator="kind")]


class SetPlan(Strict):
    kind: Literal["set_plan"]
    steps: list[Step] = Field(min_length=1, max_length=7)
    review_on: list[ReviewEvent] = Field(default=[], max_length=2)
    review_after_days: int | None = Field(default=None, ge=1, le=7)


class CancelPlan(Strict):
    kind: Literal["cancel_plan"]
    plan_id: str = Field(max_length=20)


class ContinuePlan(Strict):
    kind: Literal["continue_plan"]
    plan_id: str = Field(max_length=20)


Action = Annotated[
    Observe | NoOp | Move | Take | Drop | LeaveMark | Say | Rest | SetPlan | CancelPlan, Field(discriminator="kind")
]
PlanAction = Annotated[
    Observe | NoOp | Move | Take | Drop | LeaveMark | Say | Rest | SetPlan | CancelPlan | ContinuePlan, Field(discriminator="kind")
]
ACTION_KINDS = ("observe", "no_op", "move", "take", "drop", "leave_mark", "say", "rest", "set_plan", "cancel_plan")
PLAN_ACTION_KINDS = (*ACTION_KINDS, "continue_plan")


class CreateGoal(Strict):
    op: Literal["create"]
    text: OwnText
    sources: Sources = []


class ReviseGoal(Strict):
    op: Literal["revise"]
    goal_id: str = Field(max_length=20)
    revision: int = Field(ge=1)
    text: OwnText
    sources: Sources = []


class MoveGoal(Strict):
    op: Literal["pause", "resume", "complete", "abandon"]
    goal_id: str = Field(max_length=20)
    revision: int = Field(ge=1)
    sources: Sources = []


GoalChange = Annotated[CreateGoal | ReviseGoal | MoveGoal, Field(discriminator="op")]


class WriteNote(Strict):
    op: Literal["write"]
    text: OwnText
    sources: Sources = []


class CorrectNote(Strict):
    op: Literal["correct"]
    note_id: str = Field(max_length=20)
    text: OwnText
    sources: Sources = []


class RetractNote(Strict):
    op: Literal["retract"]
    note_id: str = Field(max_length=20)


NoteChange = Annotated[WriteNote | CorrectNote | RetractNote, Field(discriminator="op")]


class Decision(Strict):
    action: Action
    goal_changes: list[GoalChange] = Field(max_length=5)
    memory_note: NoteChange | None


class PlanDecision(Decision):
    """Bentuk jawaban sejak natural-6. Versi lama tetap menolak continue_plan dengan alasan yang sama seperti dulu."""

    action: PlanAction


STEP = TypeAdapter(Step)
ACTION = TypeAdapter(PlanAction)


class Place(Strict):
    place_id: str
    capacity: dict[Thing, int]
    stock: dict[Thing, int]
    waiting: dict[Thing, int] = {"water": 0, "fiber": 0}


class Mark(Strict):
    mark_id: str
    author: str
    place_id: str
    day: int
    text: str


class Message(Strict):
    message_id: str
    sender: str
    recipient: str
    day: int
    text: str


class GoalVersion(Strict):
    revision: int
    text: str
    status: GoalStatus
    day: int
    origin_decision_id: str
    sources: list[str] = []


class Goal(Strict):
    goal_id: str
    agent_id: str
    versions: list[GoalVersion]

    @property
    def now(self) -> GoalVersion:
        return self.versions[-1]


class NoteVersion(Strict):
    revision: int
    text: str | None
    day: int
    origin_decision_id: str
    sources: list[str] = []


class Note(Strict):
    note_id: str
    agent_id: str
    versions: list[NoteVersion]

    @property
    def now(self) -> NoteVersion:
        return self.versions[-1]


class Fact(Strict):
    event_id: str
    day: int
    action: str
    status: str
    reason: str | None = None


def _without(names: tuple[str, ...], data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None or key not in names}


class StandingPlan(Strict):
    """review_after, asked dan postponed hanya terisi sejak natural-6, dan tidak ditulis ke event lama."""

    plan_id: str
    decision_id: str
    event_id: str | None = None
    steps: list[Step]
    position: int = 0
    start_day: int
    end_day: int
    review_on: list[ReviewEvent] = []
    review_day: int | None = None
    review_after: int | None = None
    asked: bool | None = None
    postponed: int | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _without(("review_after", "asked", "postponed"), handler(self))


class PlanEnd(Strict):
    plan_id: str
    day: int
    how: str
    steps_done: int
    steps_total: int


class LocalView(Strict):
    place_id: str
    stock: dict[Thing, int]
    present: list[str]
    marks: list[str]


class Being(Strict):
    agent_id: str
    place_id: str
    carrying: dict[Thing, int]
    energy_ae: int
    resting_until: int | None = None
    woke_on: int | None = None
    waiting_since: int | None = None
    plan: StandingPlan | None = None
    plan_ended: tuple[int, str] | None = None
    last_plan: PlanEnd | None = None
    ruling_decision: str | None = None
    goals: dict[str, Goal] = {}
    notes: dict[str, Note] = {}
    inbox: list[Message] = []
    facts: list[Fact] = []
    known: list[str] = []
    answered_on: int | None = None
    withheld: list[str] = []
    last_view: LocalView | None = None

    @field_validator("plan_ended", mode="before")
    @classmethod
    def _from_json(cls, value: Any) -> Any:
        return tuple(value) if isinstance(value, list) else value


class Turn(Strict):
    agent_id: str
    eligible: bool
    opportunity_id: str | None = None
    decision_id: str | None = None
    agent_triggers: list[str] = []
    protocol_triggers: list[str] = []
    waiting_since: int | None = None
    not_scheduled: str | None = None


class Chosen(Strict):
    decision_id: str
    event_id: str
    outcome: Outcome
    valid: bool
    action: PlanAction | None = None


class Acted(Strict):
    source: Literal["decision", "standing_plan", "continued_plan"]
    decision_id: str
    event_id: str
    status: Literal["done", "conflict", "failed"]


class Seen(Strict):
    id: str
    resting: bool


class NaturalObservation(Strict):
    observation_id: str
    day: int
    agent_id: str
    place_id: str
    stock: dict[Thing, int]
    capacity: dict[Thing, int]
    neighbours: dict[str, str]
    present: list[Seen]
    marks: list[Mark]
    messages: list[Message]
    carrying: dict[Thing, int]
    energy_ae: int
    goals: list[Goal]
    notes: list[Note]
    facts: list[Fact]
    plan: StandingPlan | None
    left_out: list[str] = []
    why_now: dict[str, list[str]] = {}
    billing_cycle: str | None = None
    last_plan: PlanEnd | None = None


class Flow(Strict):
    start: int
    regrown: int = 0
    used: int = 0
    decayed: int | None = None


class NaturalState(Strict):
    schema_version: int = NATURAL_SCHEMA
    world_kind: Literal["natural"] = "natural"
    world_id: str
    horizon: int
    day: int = 0
    log_seq: int = 0
    queue: list[NaturalItem]
    places: dict[str, Place]
    beings: dict[str, Being]
    marks: dict[str, Mark] = {}
    mail: list[Message] = []
    observations: dict[str, NaturalObservation] = {}
    turns: dict[str, Turn] = {}
    order: list[str] = []
    chosen: dict[str, Chosen] = {}
    acted: dict[str, Acted] = {}
    flow: dict[Thing, Flow] = {}
    closed: dict[str, Outcome] = {}
    corrected: dict[str, int] = {}
    cycle_id: str | None = None
    energy_period: int = 0
    savings_cap_ae: int | None = None


class NaturalItem(QueueItem):
    phases: ClassVar[tuple[str, ...]] = NATURAL_PHASES


class NaturalAnswer(Strict):
    day: int = Field(ge=1)
    agent_id: str
    outcome: Outcome = "ok"
    decision: Any = None
    usage: Usage | None = None
    sent: bool = True


class NaturalFixture(Strict):
    fixture_id: str = Field(pattern=r"^[a-z0-9_]{3,60}$")
    label: str
    generator: Literal["demo", "diam"]
    answers: list[NaturalAnswer] = []


class NaturalConfig(Strict):
    guidance: Literal["observe"] = "observe"
    mode: Literal["fixture", "live"] = "fixture"
    seed: int = 42
    population: int = Field(default=10, ge=10, le=10)
    days: int = Field(default=30, ge=1)
    seconds_per_day: float = Field(default=0, ge=0)
    max_decisions_per_agent_day: Literal[1] = 1
    max_plan_days: int = Field(default=7, ge=1, le=7)
    initial_goals: list[str] = Field(default=[], max_length=0)
    assigned_roles: list[str] = Field(default=[], max_length=0)
    scripted_events: list[str] = Field(default=[], max_length=0)
    social_currency: None = None
    universal_reward: None = None
    observer_feedback: Literal[False] = False
    allow_paid_calls: bool = False
    energy_ae: int = Field(default=100_000, ge=0, le=6_000_000)
    model_id: str | None = None
    placement: Literal["baku", "kontrol"] = "baku"
    option_order: Literal["baku", "terbalik", "undi"] | None = None
    refill: Literal["siklus", "tabungan"] | None = None


class NaturalManifest(Strict):
    world_kind: Literal["natural"] = "natural"
    run_id: str
    world_id: str
    created_at: str
    schema_version: int = NATURAL_SCHEMA
    rules_version: str = NATURAL_RULES
    prompt_version: str
    adapter_version: str
    provider_id: str
    pricing_version: str
    sampling: dict[str, Any]
    config: NaturalConfig
    fixture: NaturalFixture | None = None
    audit: dict[str, Any]
    content_sha256: str
    measures_text: bool | None = None


NaturalState.model_rebuild()
