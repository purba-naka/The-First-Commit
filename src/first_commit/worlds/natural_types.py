from __future__ import annotations

from typing import Annotated, Any, ClassVar, Literal

from pydantic import AfterValidator, BeforeValidator, Field, TypeAdapter, ValidationInfo, create_model, field_validator, model_serializer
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
    "natural-7": {"say": 240, "own": 320},
    "natural-8": {"say": 240, "own": 320},
    "natural-9": {"say": 240, "own": 320},
    "natural-10": {"say": 240, "own": 320},
    "natural-11": {"say": 240, "own": 320},
    "natural-12": {"say": 240, "own": 320},
    "natural-13": {"say": 240, "own": 320},
    "natural-14": {"say": 240, "own": 320},
    "natural-15": {"say": 240, "own": 320},
    "natural-16": {"say": 240, "own": 320},
    "natural-17": {"say": 240, "own": 320},
    "natural-18": {"say": 240, "own": 320},
    "natural-19": {"say": 240, "own": 320},
}

GUIDE_RULES = frozenset({"natural-19"})
BOX_RULES = frozenset({"natural-18"}) | GUIDE_RULES
TALK_RULES = frozenset({"natural-17"}) | BOX_RULES
WARN_RULES = frozenset({"natural-16"}) | TALK_RULES
CHECK_RULES = frozenset({"natural-15"}) | WARN_RULES
TIDY_RULES = frozenset({"natural-14"}) | CHECK_RULES
ONLY_FILE_RULES = frozenset({"natural-13"}) | TIDY_RULES
FILE_RULES = frozenset({"natural-12"}) | ONLY_FILE_RULES
BUILD_RULES = frozenset({"natural-11"}) | FILE_RULES
SHARE_RULES = frozenset({"natural-10"}) | BUILD_RULES
WIDE_RULES = frozenset({"natural-7", "natural-9"}) | SHARE_RULES
USEFUL_RULES = frozenset({"natural-8", "natural-9"}) | SHARE_RULES
KEEP_PLAN_RULES = frozenset({"natural-6"}) | WIDE_RULES | USEFUL_RULES
TOOL_DAYS, WORKSHOP_DAYS = 30, 90
SITE_DAYS, SITE_LOSS_EVERY = 60, 4
BASKET_LIMIT = 7
OWN_FILE = "AKU.md"
OWN_FILE_LIMIT, FILE_LIMIT, LINE_LIMIT, QUERY_LIMIT = 1200, 1500, 160, 60
OTHER_FILES, FILE_LINES, FILE_CHANGES, FOUND_NOTES = 5, 20, 3, 3
TIDY_EVERY, TIDY_CHANGES, LONG_LINE, PREVIEW = 10, 10, 200, 80
ONE_FILE_LIMIT, ONE_FILE_LINES, SPEECH_LIMIT = 2000, 30, 240
FIRST_BOX, BOXES = "umum", 6
GUIDE_FILE, GUIDE_LIMIT, GUIDE_SHOWN_AT = "KELOLA.md", 600, 85
START_GUIDE = (
    "Sebelum menulis satu baris: apakah ini masih berguna sepuluh hari lagi, atau sudah terlihat di keadaan hari ini? Adakah baris lama "
    "tentang hal yang sama yang bisa diperbaiki atau digabung? Saat merapikan: baris mana yang sudah lewat atau tidak benar lagi, dan mana "
    "yang pernah kupakai untuk memilih? Kotak mana yang terlalu sempit, dan mana yang tidak terpakai? Apakah panduan ini masih cocok untukku?"
)

Thing = Literal["water", "fiber"]
Good = Literal["water", "fiber", "wood", "clay", "stone"]
ToolKind = Literal["basket", "raft", "jar", "tool"]
SiteKind = Literal["workshop", "garden", "bridge"]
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
Name = Annotated[str, Field(pattern=r"^[a-z0-9]{1,16}$")]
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


class MoveTo(Strict):
    kind: Literal["move"]
    to: Name


class TakeAny(Take):
    """Nama apa pun diterima, supaya daftar barang yang ada tidak bocor lewat alasan penolakan."""

    item: Name


class DropAny(Drop):
    item: Name


class Combine(Strict):
    kind: Literal["combine"]
    items: list[Name] = Field(min_length=2, max_length=2)


class Give(Strict):
    kind: Literal["give"]
    target_id: str = Field(max_length=10)
    item: Name


class Ask(Strict):
    kind: Literal["ask"]
    target_id: str = Field(max_length=10)
    item: Name


class Build(Strict):
    kind: Literal["build"]
    item: Name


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
NewStep = Annotated[MoveTo | TakeAny | DropAny | Combine | Give | Build, Field(discriminator="kind")]
AnyStep = Step | NewStep


class SetPlan(Strict):
    kind: Literal["set_plan"]
    steps: list[Step] = Field(min_length=1, max_length=7)
    review_on: list[ReviewEvent] = Field(default=[], max_length=2)
    review_after_days: int | None = Field(default=None, ge=1, le=7)


class AnyPlan(SetPlan):
    steps: list[AnyStep] = Field(min_length=1, max_length=7)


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
AnyAction = PlanAction | Annotated[MoveTo | TakeAny | DropAny | Combine | Give | Ask | Build | AnyPlan, Field(discriminator="kind")]
ACTION_KINDS = ("observe", "no_op", "move", "take", "drop", "leave_mark", "say", "rest", "set_plan", "cancel_plan")
PLAN_ACTION_KINDS = (*ACTION_KINDS, "continue_plan")
USEFUL_ACTION_KINDS = (*PLAN_ACTION_KINDS, "combine")
SHARE_ACTION_KINDS = (*USEFUL_ACTION_KINDS, "give", "ask")
BUILD_ACTION_KINDS = (*SHARE_ACTION_KINDS, "build")
TALK_ACTION_KINDS = tuple(kind for kind in BUILD_ACTION_KINDS if kind != "say")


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


def _number(value: Any) -> Any:
    """Baris ditampilkan sebagai #7, jadi "#7" dan "7" diterima seperti 7."""
    bare = value.strip().removeprefix("#") if isinstance(value, str) else ""
    return int(bare) if bare.isascii() and bare.isdigit() and len(bare) < 7 else value


LineNumber = Annotated[int, BeforeValidator(_number)]


class AddLine(Strict):
    op: Literal["add"]
    file: str
    text: str


class ChangeLine(Strict):
    op: Literal["change"]
    line: LineNumber
    text: str
    file: str | None = None


class RemoveLine(Strict):
    op: Literal["remove"]
    line: LineNumber
    file: str | None = None


class OpenFile(Strict):
    op: Literal["open"]
    file: str


class FindNotes(Strict):
    op: Literal["find"]
    text: str


FileChange = Annotated[AddLine | ChangeLine | RemoveLine | OpenFile | FindNotes, Field(discriminator="op")]
FILE_CHANGE = TypeAdapter(FileChange)


class MergeLines(Strict):
    op: Literal["merge"]
    lines: list[LineNumber] = Field(min_length=2, max_length=FILE_LINES)
    text: str


class Remove(Strict):
    """Tepat satu sasaran: beberapa baris, satu berkas, atau satu catatan lama. line diterima untuk satu baris."""

    op: Literal["remove"]
    line: LineNumber | None = None
    lines: list[LineNumber] | None = Field(default=None, min_length=1, max_length=FILE_LINES)
    file: str | None = None
    note: str | None = None


TIDY_CHANGE = TypeAdapter(Annotated[AddLine | ChangeLine | MergeLines | Remove | OpenFile | FindNotes, Field(discriminator="op")])


class AddOwn(Strict):
    """file boleh ikut ditulis karena kebiasaan, tetapi semua baris masuk ke AKU.md."""

    op: Literal["add"]
    text: str
    file: str | None = None


ONE_CHANGE = TypeAdapter(Annotated[AddOwn | ChangeLine | MergeLines | Remove | FindNotes, Field(discriminator="op")])


class Box(Strict):
    """Satu bagian AKU.md sejak natural-18. when_full menentukan nasib baris baru atau baris tertua saat jatahnya habis."""

    name: str
    limit: LineNumber
    when_full: Literal["tolak", "lepas_tertua"] = "tolak"


class AddBoxed(AddOwn):
    """Tanpa box, baris masuk ke kotak pertama."""

    box: str | None = None


class ChangeBoxed(ChangeLine):
    box: str | None = None


class MergeBoxed(MergeLines):
    lines: list[LineNumber] = Field(min_length=2, max_length=ONE_FILE_LINES)
    box: str | None = None


class MoveLines(Strict):
    op: Literal["move"]
    lines: list[LineNumber] = Field(min_length=1, max_length=ONE_FILE_LINES)
    box: str


class RemoveBoxed(Strict):
    op: Literal["remove"]
    line: LineNumber | None = None
    lines: list[LineNumber] | None = Field(default=None, min_length=1, max_length=ONE_FILE_LINES)
    note: str | None = None


class Allocate(Strict):
    op: Literal["allocate"]
    boxes: list[Box] = Field(min_length=1, max_length=BOXES)


class SetGuide(Strict):
    op: Literal["guide"]
    text: str


class OpenGuide(Strict):
    op: Literal["open"]
    file: Literal["KELOLA.md"]


BoxChange = AddBoxed | ChangeBoxed | MergeBoxed | MoveLines | RemoveBoxed | FindNotes | Allocate
BOX_CHANGE = TypeAdapter(Annotated[BoxChange, Field(discriminator="op")])
GUIDE_CHANGE = TypeAdapter(Annotated[BoxChange | SetGuide | OpenGuide, Field(discriminator="op")])


class PlanDecision(Decision):
    """Bentuk jawaban sejak natural-6. Versi lama tetap menolak continue_plan dengan alasan yang sama seperti dulu."""

    action: PlanAction


def _shape(name: str, *moves: Any, outside: Any = None) -> type[PlanDecision]:
    """Bentuk jawaban satu versi aturan: hanya tindakan yang memang ada di dunia itu. outside tidak boleh menjadi langkah."""
    steps = Annotated[Observe | NoOp, Field()]
    for move in moves:
        steps = steps | move
    options = Annotated[steps, Field(discriminator="kind")]
    plan = create_model(f"{name}Plan", __base__=SetPlan, steps=(list[options], Field(min_length=1, max_length=7)))
    others = steps | LeaveMark | Say | Rest | plan | CancelPlan | ContinuePlan
    action = Annotated[others if outside is None else others | outside, Field(discriminator="kind")]
    return create_model(name, __base__=PlanDecision, action=(action, ...))


BuildingDecision = _shape("BuildingDecision", MoveTo, TakeAny, DropAny, Combine, Give, Build, outside=Ask)


class FileDecision(BuildingDecision):
    """file_changes diperiksa satu per satu di files.py, supaya satu perubahan yang salah tidak membatalkan keputusan."""

    file_changes: Any = None


class OnlyFileDecision(FileDecision):
    """Tanpa jurnal. memory_note yang terlanjur dikirim diabaikan, supaya kebiasaan lama tidak membatalkan keputusan."""

    memory_note: Annotated[None, BeforeValidator(lambda _: None)] = None


class CheckedDecision(OnlyFileDecision):
    """check adalah coretan sebelum memilih. Isinya tidak dipakai engine, jadi bentuk dan panjangnya tidak membatalkan apa pun."""

    check: Any = None


class TalkingDecision(CheckedDecision):
    """message diperiksa di speech_events, supaya pesan yang salah tidak membatalkan tindakannya."""

    message: Any = None


SHAPES: dict[str, type[Decision]] = {
    "natural-6": PlanDecision,
    "natural-7": _shape("WideDecision", MoveTo, Take, Drop),
    "natural-8": _shape("UsefulDecision", Move, TakeAny, DropAny, Combine),
    "natural-9": _shape("WideUsefulDecision", MoveTo, TakeAny, DropAny, Combine),
    "natural-10": _shape("SharingDecision", MoveTo, TakeAny, DropAny, Combine, Give, outside=Ask),
    "natural-11": BuildingDecision,
    "natural-12": FileDecision,
    "natural-13": OnlyFileDecision,
    "natural-14": OnlyFileDecision,
    "natural-15": CheckedDecision,
    "natural-16": CheckedDecision,
    "natural-17": TalkingDecision,
    "natural-18": TalkingDecision,
    "natural-19": TalkingDecision,
}

STEP = TypeAdapter(AnyStep)
ACTION = TypeAdapter(AnyAction)


class Place(Strict):
    place_id: str
    capacity: dict[Good, int]
    stock: dict[Good, int]
    waiting: dict[Good, int] = {"water": 0, "fiber": 0}


class Tool(Strict):
    """holder adalah ID individu atau lokasi. Di lokasi, alat baru bisa diambil mulai ready_on."""

    tool_id: str
    kind: ToolKind
    made_by: str
    made_day: int
    last_day: int
    holder: str
    ready_on: int = 0


class Site(Strict):
    """Tempat bangunan di satu lokasi. placed_by menghitung unit yang dipasang tiap individu pada pembangunan sekarang."""

    place_id: str
    kind: SiteKind
    needs: dict[Good, int]
    placed: dict[Good, int]
    placed_by: dict[str, int] = {}
    stands_until: int | None = None


def _filled(names: tuple[str, ...], data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None or key not in names}


class Known(Strict):
    """Yang diingat dari satu lokasi, seperti saat terakhir dilihat. paths kosong bila belum pernah didatangi.

    site hanya terisi sejak natural-11, dan tidak ditulis ke event lama."""

    place_id: str
    day: int
    stock: dict[Good, int]
    paths: dict[str, str] | None = None
    site: str | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("site",), handler(self))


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


class Request(Strict):
    request_id: str
    sender: str
    recipient: str
    day: int
    item: str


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
    """what hanya terisi sejak natural-7, dan tidak ditulis ke event lama."""

    event_id: str
    day: int
    action: str
    status: str
    reason: str | None = None
    what: str | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("what",), handler(self))




class StandingPlan(Strict):
    """review_after, asked dan postponed hanya terisi sejak natural-6, dan tidak ditulis ke event lama."""

    plan_id: str
    decision_id: str
    event_id: str | None = None
    steps: list[AnyStep]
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
        return _filled(("review_after", "asked", "postponed"), handler(self))


class PlanEnd(Strict):
    plan_id: str
    day: int
    how: str
    steps_done: int
    steps_total: int


class LocalView(Strict):
    place_id: str
    stock: dict[Good, int]
    present: list[str]
    marks: list[str]


class FileLine(Strict):
    """number tetap sama seumur baris itu dan tidak pernah dipakai ulang. day adalah hari terakhir teksnya ditulis."""

    number: int
    day: int
    text: str


class OwnFile(Strict):
    """opened hanya terisi sejak natural-14."""

    lines: list[FileLine]
    changed: int
    opened: int | None = None


class Lookup(Strict):
    kind: Literal["open", "find"]
    what: str


class Refusal(Strict):
    day: int
    op: str
    reason: str


class Desk(Strict):
    """Berkas pribadi satu individu. lookup dan refused habis setelah ia menjawab berikutnya.

    tidied adalah hari terakhir seluruh isinya ditampilkan, atau hari baris pertamanya ditulis.
    single hanya terisi sejak natural-17, saat AKU.md menjadi satu-satunya berkas. Sejak natural-18, files memuat isi tiap
    kotak menurut namanya. guide hanya terisi sejak natural-19, dan guide_changed kosong selama isinya masih isi awal."""

    files: dict[str, OwnFile] = {}
    last_number: int = 0
    lookup: Lookup | None = None
    refused: list[Refusal] = []
    tidied: int | None = None
    single: bool | None = None
    boxes: list[Box] | None = None
    guide: str | None = None
    guide_changed: int | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("single", "boxes", "guide", "guide_changed"), handler(self))


class FileCard(Strict):
    """opened dan last hanya terisi sejak natural-14, dan tidak ditulis ke event lama."""

    name: str
    used: int
    changed: int
    opened: int | None = None
    last: FileLine | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("opened", "last"), handler(self))


class Opened(Strict):
    kind: Literal["open", "find"]
    what: str
    lines: list[FileLine] = []
    notes: list[Note] = []


class BoxView(Box):
    used: int
    numbers: list[int]


class DeskView(Strict):
    """whole memuat isi semua berkas pada hari merapikan, sejak natural-14. single hanya terisi sejak natural-17.

    Sejak natural-18 lines memuat baris semua kotak, dan boxes menyebut nomornya. guide kosong bila hari itu tidak ditampilkan."""

    used: int
    lines: list[FileLine]
    files: list[FileCard]
    opened: Opened | None
    refused: list[Refusal]
    notes_hidden: int
    whole: dict[str, list[FileLine]] | None = None
    single: bool | None = None
    boxes: list[BoxView] | None = None
    guide: str | None = None
    guide_used: int | None = None
    guide_changed: int | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("whole", "single", "boxes", "guide", "guide_used", "guide_changed"), handler(self))


class Said(Strict):
    """Pesan terakhir yang dikirim bersama tindakan. text kosong bila isinya ditolak."""

    day: int
    to: str
    status: Literal["done", "failed"]
    reason: str | None = None
    text: str | None = None


class Being(Strict):
    """desk hanya terisi sejak natural-12 dan last_said sejak natural-17, dan tidak ditulis ke keadaan dunia lama."""

    agent_id: str
    place_id: str
    carrying: dict[Good, int]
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
    places_seen: dict[str, Known] = {}
    asked_of_me: list[Request] = []
    tried: dict[str, str | None] = {}

    desk: Desk | None = None
    last_said: Said | None = None

    @field_validator("plan_ended", mode="before")
    @classmethod
    def _from_json(cls, value: Any) -> Any:
        return tuple(value) if isinstance(value, list) else value

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("desk", "last_said"), handler(self))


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
    action: AnyAction | None = None


class Acted(Strict):
    source: Literal["decision", "standing_plan", "continued_plan"]
    decision_id: str
    event_id: str
    status: Literal["done", "conflict", "failed"]


class Seen(Strict):
    """carrying dan tools hanya terisi sejak natural-10, dan tidak ditulis ke event lama."""

    id: str
    resting: bool
    carrying: dict[Good, int] | None = None
    tools: list[ToolKind] | None = None

    @model_serializer(mode="wrap")
    def _old_shape(self, handler: Any) -> dict[str, Any]:
        return _filled(("carrying", "tools"), handler(self))


class StepCheck(Strict):
    """Langkah rencana hari ini yang pasti gagal menurut pengamatan individu itu sendiri."""

    step: int
    action: str
    reason: str


class NaturalObservation(Strict):
    observation_id: str
    day: int
    agent_id: str
    place_id: str
    stock: dict[Good, int]
    capacity: dict[Good, int]
    neighbours: dict[str, str]
    present: list[Seen]
    marks: list[Mark]
    messages: list[Message]
    carrying: dict[Good, int]
    energy_ae: int
    goals: list[Goal]
    notes: list[Note]
    facts: list[Fact]
    plan: StandingPlan | None
    left_out: list[str] = []
    why_now: dict[str, list[str]] = {}
    billing_cycle: str | None = None
    last_plan: PlanEnd | None = None
    known_places: list[Known] | None = None
    tools: list[Tool] | None = None
    tools_here: list[Tool] | None = None
    tried: dict[str, str | None] | None = None
    carry_limit: int | None = None
    requests: list[Request] | None = None
    site: Site | None = None
    desk: DeskView | None = None
    plan_check: StepCheck | None = None
    last_said: Said | None = None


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
    flow: dict[Good, Flow] = {}
    tools: dict[str, Tool] = {}
    sites: dict[str, Site] = {}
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
    energy_ae: int = Field(default=100_000, ge=0, le=60_000_000)
    model_id: str | None = None
    placement: Literal["baku", "kontrol"] = "baku"
    option_order: Literal["baku", "terbalik", "undi"] | None = None
    refill: Literal["siklus", "tabungan"] | None = None


class NaturalOrigin(Strict):
    """Dunia yang dilanjutkan dengan aturan baru. state adalah keadaan induk pada akhir day, tanpa catatan kerja hari itu."""

    run_id: str
    world_id: str
    rules_version: str
    day: int = Field(ge=1)
    state: NaturalState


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
    origin: NaturalOrigin | None = None


NaturalState.model_rebuild()
NaturalOrigin.model_rebuild()
NaturalManifest.model_rebuild()
