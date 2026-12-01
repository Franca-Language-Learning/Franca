"""Models and path parameters that the course, lesson and review routes share (the M1 contract, decision record 0004).

Item keys are the stable keys of franca.catalogue (language:type:slug, with #<slug> for a sense, a rule step or an
activity). Times are UTC in ISO 8601 with milliseconds and Z, as in the database. Text from a language pack has its
target-language form in tl and its English in en.
"""

from typing import Annotated, Any, Literal, NoReturn

from fastapi import HTTPException, Path, status
from pydantic import BaseModel, Field

# The patterns are the ones in contracts/pack/common.schema.json and the CHECK on catalogue_item.item_key.
LANGUAGE_PATTERN = r"^[a-z]{2,3}$"
ITEM_KEY_PATTERN = r"^[a-z]{2,3}(-[a-z0-9]{2,8})?:[a-z]+(-[a-z]+)*:[a-z0-9]+(-[a-z0-9]+)*$"
NODE_KEY_PATTERN = r"^[a-z]{2,3}(-[a-z0-9]{2,8})?:(level|stage|unit|module):[a-z0-9]+(-[a-z0-9]+)*$"
LESSON_KEY_PATTERN = r"^[a-z]{2,3}(-[a-z0-9]{2,8})?:lesson:[a-z0-9]+(-[a-z0-9]+)*$"
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
UUID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"

Language = Annotated[str, Path(pattern=LANGUAGE_PATTERN, description="The course language: the pack's ISO 639 code, such as fx")]
UnitKey = Annotated[str, Path(pattern=NODE_KEY_PATTERN, max_length=139, description="The key of a unit, such as fx:unit:a1-u05")]
LessonKey = Annotated[
    str, Path(pattern=LESSON_KEY_PATTERN, max_length=139, description="The key of a lesson, such as fx:lesson:a1-u05-l03")
]
ItemKey = Annotated[str, Path(pattern=ITEM_KEY_PATTERN, max_length=139, description="An item key, such as fx:lexeme:zakje")]
ActivityId = Annotated[str, Path(pattern=SLUG_PATTERN, max_length=60, description="The activity's id in its lesson file, such as fill-gap")]
Sha256 = Annotated[str, Path(pattern=SHA256_PATTERN, description="The SHA-256 of the media file")]
RunUuid = Annotated[str, Path(pattern=UUID_PATTERN, description="The UUID of the lesson run, made by the device that started it")]
SessionUuid = Annotated[str, Path(pattern=UUID_PATTERN, description="The UUID of the review session, made by the device")]

Uuid = Annotated[str, Field(pattern=UUID_PATTERN, description="A UUID made on the device, so that a request sent twice is saved once")]
# The form that the @TS checks in the database accept, so that a time in another form is refused here with 422.
TIMESTAMP_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"
Timestamp = Annotated[
    str,
    Field(
        pattern=TIMESTAMP_PATTERN,
        max_length=24,
        json_schema_extra={"format": "date-time"},
        description="UTC time in ISO 8601 with milliseconds and Z, such as 2026-12-01T09:00:00.000Z",
    ),
]
DeviceKind = Literal["desktop", "tablet", "phone"]
Level = Literal["orientation", "pre-a1", "a1", "a2", "b1", "b2", "c1", "c2", "professional"]
LessonStep = Literal["warm-up", "input", "notice", "practise", "your-turn", "wrap-up"]
LessonRole = Literal["core", "fluency", "culture", "capstone", "checkpoint", "recap"]
NodeType = Literal["level", "stage", "unit", "lesson", "module"]
NodeStatus = Literal["not_started", "started", "completed", "skipped"]
Direction = Literal["recognise", "recall", "say", "spell", "conjugate"]
CardState = Literal["new", "learning", "review", "relearning"]
ItemKind = Literal[
    "lexeme",
    "sense",
    "chunk",
    "grammar_point",
    "rule",
    "rule_step",
    "sound",
    "sound_contrast",
    "can_do",
    "course_node",
    "activity",
    "scenario",
]
ErrorType = Literal[
    "word_order",
    "agreement",
    "gender",
    "tense",
    "verb_form",
    "spelling",
    "word_choice",
    "missing_word",
    "extra_word",
    "register",
    "vowel",
    "consonant",
    "prosody",
]
# The activity types in contracts/db/seed.sql (catalogue_activity_type).
ActivityType = Literal[
    "scene_video",
    "graded_story",
    "listen_and_do",
    "rule_card",
    "worked_example",
    "rule_discovery",
    "self_explanation",
    "structured_input",
    "noticing",
    "retrieval_card",
    "picture_card",
    "cloze",
    "sentence_building",
    "sentence_workshop",
    "dictation",
    "sound_contrast",
    "script_practice",
    "shadowing",
    "translation",
    "find_and_fix",
    "gender_drill",
    "paradigm_practice",
    "prompted_speaking",
    "role_play",
    "partner_task",
    "guided_writing",
    "information_gap",
    "mediation",
    "genre_task",
    "talk_4_3_2",
    "timed_rereading",
    "review_sprint",
    "speed_listening",
    "crossword",
    "collocation_match",
    "odd_one_out",
    "article_sort",
    "memory_game",
    "guess_the_word",
    "story_game",
]
# The interface element keys in contracts/db/seed.sql (catalogue_ui_element, story E13-011).
UiElement = Literal[
    "course",
    "practise",
    "words",
    "library",
    "conversations",
    "notes",
    "more",
    "progress",
    "together",
    "settings",
    "today",
    "review",
    "lookups",
    "mix",
    "flashcards",
    "step_by_step",
    "hint",
    "answer",
    "to_check",
    "transcript",
    "listen_n",
    "step_warm_up",
    "step_input",
    "step_notice",
    "step_practise",
    "step_your_turn",
    "step_wrap_up",
    "up_next",
    "begin",
    "continue",
    "stop",
    "check",
    "redo",
    "preview",
    "english_switch",
    "grammar_switch",
    "depth_short",
    "depth_full",
    "depth_technical",
    "add_to_review",
    "end_of_lesson",
    "unit_overview",
]
# not_checked: the activity type is not marked automatically (catalogue_activity_type.auto_graded is 0).
# almost: accepted, with a typo or an accent that the learner's typo tolerance allows.
Verdict = Literal["correct", "almost", "wrong", "not_checked"]

# The answers a route gives when the learner is not signed in, or the course, node or run is not theirs or not there.
NOT_FOUND: dict[int | str, dict[str, str]] = {404: {"description": "The learner has no such course, or the course has no such item"}}


# The mark on a route that is in the contract but not built yet. The API fuzzing step (story E18-007) leaves these
# routes out, because their 501 answer is a server error. The client's generated types leave x- fields out.
STUB: dict[str, Any] = {"x-franca-stub": True}


# The answer to a device-made UUID that belongs to another learner, or that was saved with different content.
REPLAY_CONFLICT: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "The UUID belongs to another learner, or was saved with different content. The answer has no content",
        "content": {},
    }
}


def not_built(story: str) -> NoReturn:
    """The answer of a route that is in the contract but not built yet."""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, f"Not built yet: story {story}")


class Bilingual(BaseModel):
    tl: str = Field(description="In the course language")
    en: str = Field(description="In English")


class Prompt(BaseModel):
    """Text that the pack may give in the course language, in English, or both."""

    tl: str | None = Field(description="In the course language, or null")
    en: str | None = Field(description="In English, or null")


class EnglishFirst(BaseModel):
    """Text that the pack gives in English, with the course language where it has it."""

    en: str
    tl: str | None = Field(description="In the course language, or null when the pack has none")


class ItemRef(BaseModel):
    """An item with the words to show for it: for a word its lemma and gloss, for a grammar point its title."""

    key: str = Field(description="The item key")
    kind: ItemKind
    label: Bilingual


class CanDo(BaseModel):
    """A can-do descriptor (catalogue_can_do_v)."""

    key: str
    text: EnglishFirst


class NodeRef(BaseModel):
    key: str = Field(description="The key of the unit, lesson or other course node")
    type: NodeType
    title: Bilingual


class Speaker(BaseModel):
    """Who speaks in a recording, for the label beside it (story E15-016)."""

    name: str
    variety: str = Field(description="The variety code, such as fx-north")
    varietyName: str = Field(description="The variety's name in English, for the label")
    voice: Literal["recorded", "synthetic"]


class MediaRef(BaseModel):
    """A media file with a signed link. The link works for a short time; getMediaLink gives a new one."""

    sha256: str
    mime: str
    url: str = Field(description="The signed link to the file, with range requests")
    expiresAt: Timestamp
    durationMs: int | None = Field(description="For audio and video")
    width: int | None = Field(description="For pictures and video")
    height: int | None = Field(description="For pictures and video")
    alt: Prompt | None = Field(description="The description of a picture, for screen readers")
    speaker: Speaker | None = Field(description="Who is speaking in a recording, when the pack says")


class Feedback(BaseModel):
    """One remark on an answer (a row of checking_feedback)."""

    slot: int = Field(description="The gap or answer field the remark is about, from 0")
    layer: Literal["accepted_answer", "pack_rule", "languagetool", "ai"] = Field(description="The part of the checker that made the remark")
    errorType: ErrorType | None
    message: EnglishFirst
    span: tuple[int, int] | None = Field(description="Start and end of the part of the answer the remark is about, in Unicode code points")
    suggestion: str | None
    ruleKey: str | None = Field(description="The rule the remark is about, for the link to the rule card")
    stepKey: str | None = Field(description="The rule step where the answer went wrong")


class ScheduledCard(BaseModel):
    """A review card of an answer, with its grade and whether the answer moved its schedule."""

    itemKey: str = Field(
        description="The item key. In a lesson run, an item hidden on a card of the lesson, which is the word of a recall card or a word "
        "or chunk typed in a gap, has its opaque key here, as in the lesson's content, whichever activity was answered. The result of "
        "one card then does not name the word that another card asks for (decision record 0010). The item is in newItems of the "
        "end-of-lesson summary"
    )
    direction: Direction
    grade: int = Field(
        ge=1,
        le=4,
        description="1 Again, 2 Hard, 3 Good, 4 Easy, inferred from correctness, help and time (story E05-003). Time can change a "
        "Good to an Easy or an Easy to a Good, and no other grade",
    )
    gradeSource: Literal["auto", "step_by_step"] = Field(
        description="step_by_step: the answer was reached with step by step, so it is graded Hard if right and Again if wrong (story E07-008)"
    )
    gradeChangeable: bool = Field(
        description="Whether the learner may change the grade (story E05-011). False for a grade from step by step, so no change link is shown"
    )
    scheduleUpdated: bool = Field(
        description="True when the answer changed the card's schedule. An answer to a card that is due, in a review or in a lesson, "
        "changes it, including the learning and relearning steps on the same day. Practice on a card that is not due (a redo, a "
        "preview or a mixed run) changes it only if no answer has changed the item's schedule earlier in the learner's day "
        "(query schedule_updates_today)"
    )
    nextDueAt: Timestamp
