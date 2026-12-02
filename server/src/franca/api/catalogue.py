"""Routes for the course content (M1 contract, decision record 0004): the learner's courses, the course tree and Up
next, the unit overview, the lesson, the rule card, the word card, the pack's interface text, word lookups and the
owner's list of pack versions.

The routes are in the contract before they are built. A route that is not built yet answers 501 until the story
named in its docstring is done. The course tree, the unit overview and the lesson are built (story E04-002). They read
the active version of the pack through franca.catalogue, and the learner's progress through franca.study.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal, cast, get_args

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from pydantic.config import JsonDict
from sqlalchemy.orm import Session

from franca import catalogue, study
from franca.api import examples
from franca.api.course_types import (
    ITEM_KEY_PATTERN,
    NOT_FOUND,
    REPLAY_CONFLICT,
    STUB,
    ActivityType,
    Bilingual,
    CanDo,
    CardState,
    EnglishFirst,
    ItemKey,
    ItemKind,
    ItemRef,
    Language,
    LessonKey,
    LessonRole,
    LessonStep,
    Level,
    MediaRef,
    NodeRef,
    NodeStatus,
    NodeType,
    Prompt,
    Speaker,
    Timestamp,
    UiElement,
    UnitKey,
    Uuid,
    not_built,
)
from franca.api.dependencies import NOT_SIGNED_IN, Db, OwnerOnly, SignedIn
from franca.api.exercises import AnswerSlot, ChoiceContent, ChoiceOption, RetrievalContent, Rung, Segment, TypedContent
from franca.api.media_links import MediaLinks, media_links
from franca.api.recall_keys import RecallKeys, recall_keys
from franca.platform import utc_now

ANSWERS = {**NOT_SIGNED_IN, **NOT_FOUND}

# --- the learner's courses


class Variety(BaseModel):
    code: str = Field(description="The variety code, such as fx-north")
    nameEn: str
    productive: bool = Field(description="Whether learners can choose to speak and write this variety")


RuleDepth = Literal["short", "full", "technical"]

_ENROLMENT: JsonDict = {
    "language": "fx",
    "variety": {"code": "fx-north", "nameEn": "Northern fixture", "productive": True},
    "dailyMinutes": 30,
    "ruleDepth": "full",
    "status": "active",
    "startedAt": "2026-12-01T08:55:00.000Z",
}


class Enrolment(BaseModel):
    """The learner's enrolment in a course (study_enrolment)."""

    model_config = ConfigDict(json_schema_extra={"examples": [_ENROLMENT]})

    language: str
    variety: Variety = Field(description="The variety the learner chose to speak and write")
    dailyMinutes: int
    ruleDepth: RuleDepth = Field(description="The explanation depth for rule cards in this course. full is the default")
    status: Literal["active", "paused", "ended"]
    startedAt: Timestamp


class EnrolmentIn(BaseModel):
    varietyCode: str | None = Field(
        default=None, max_length=20, description="A productive variety of the pack. Without it, the pack's first productive variety"
    )
    dailyMinutes: int = Field(default=30, ge=5, le=240)
    ruleDepth: RuleDepth = "full"


class CourseOut(BaseModel):
    language: str = Field(description="The pack's ISO 639 code, used in the course paths")
    nameEn: str
    script: str = Field(description="The ISO 15924 script code, such as Latn")
    direction: Literal["ltr", "rtl"]
    packVersion: str = Field(description="The active version of the pack, such as 1.4.0")
    varieties: list[Variety]
    enrolment: Enrolment | None = Field(description="The learner's enrolment, or null when the learner is not enrolled")


class CourseList(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "courses": [
                        {
                            "language": "fx",
                            "nameEn": "Fixture language",
                            "script": "Latn",
                            "direction": "ltr",
                            "packVersion": "0.1.0",
                            "varieties": [
                                {"code": "fx-north", "nameEn": "Northern fixture", "productive": True},
                                {"code": "fx-south", "nameEn": "Southern fixture", "productive": False},
                            ],
                            "enrolment": _ENROLMENT,
                        }
                    ]
                }
            ]
        }
    )

    courses: list[CourseOut] = Field(description="The courses that have an active pack version, with the learner's enrolment in each")


# --- the course tree and Up next


class TreeNode(BaseModel):
    key: str
    type: NodeType
    title: Bilingual
    level: Level | None
    position: int = Field(ge=0, description="The node's place among its parent's children, from 0")
    estimatedMinutes: int | None
    role: LessonRole | None = Field(description="For a lesson: core, fluency, culture, capstone, checkpoint or recap. Null for other nodes")
    status: NodeStatus = Field(description="The learner's progress. No node is locked: any lesson can be opened")
    children: list[TreeNode]


class CourseTree(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "language": "fx",
                    "packVersion": "0.1.0",
                    "levels": [
                        {
                            "key": "fx:level:a1",
                            "type": "level",
                            "title": {"tl": "Fixture A1", "en": "A1"},
                            "level": "a1",
                            "position": 0,
                            "estimatedMinutes": None,
                            "role": None,
                            "status": "started",
                            "children": [
                                {
                                    **examples.UNIT,
                                    "level": "a1",
                                    "position": 4,
                                    "estimatedMinutes": 240,
                                    "role": None,
                                    "status": "started",
                                    "children": [
                                        {
                                            "key": "fx:lesson:a1-u05-l03",
                                            "type": "lesson",
                                            "title": examples.LESSON_TITLE,
                                            "level": "a1",
                                            "position": 2,
                                            "estimatedMinutes": 30,
                                            "role": "core",
                                            "status": "not_started",
                                            "children": [],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    )

    language: str
    packVersion: str
    levels: list[TreeNode] = Field(description="The top of the tree, in order, with their stages, units and lessons")


class UpNextLesson(BaseModel):
    key: str
    title: Bilingual
    unit: NodeRef
    estimatedMinutes: int | None
    runUuid: str | None = Field(description="The learner's unfinished run of this lesson, to resume, or null")


class UpNext(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "lesson": {
                        "key": "fx:lesson:a1-u05-l03",
                        "title": examples.LESSON_TITLE,
                        "unit": examples.UNIT,
                        "estimatedMinutes": 30,
                        "runUuid": None,
                    },
                    "reason": "next",
                }
            ]
        }
    )

    lesson: UpNextLesson | None = Field(description="Null when the learner has finished every lesson of the course")
    reason: Literal["resume", "next", "finished"] = Field(
        description="resume: the learner has an unfinished run of the lesson. next: the first lesson not completed, in unit order"
    )


# --- the unit overview


class BuildsOn(BaseModel):
    item: ItemRef
    weight: Literal["core", "support"]
    taughtIn: NodeRef | None = Field(description="The lesson where the item is taught, or null when it is from outside the course tree")


class UnitLesson(BaseModel):
    key: str
    title: Bilingual
    role: LessonRole
    position: int
    estimatedMinutes: int | None
    status: NodeStatus
    teaches: list[ItemRef]
    buildsOn: list[BuildsOn]
    returnsIn: list[NodeRef] = Field(description="Lessons and units where this lesson's content comes back")


class UnitOverview(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "fx:unit:a1-u05",
                    "title": examples.UNIT["title"],
                    "level": "a1",
                    "estimatedMinutes": 240,
                    "canDos": [{"key": "fx:can-do:a1-shop", "text": {"en": "Fixture can-do in English.", "tl": None}}],
                    "lessons": [
                        {
                            "key": "fx:lesson:a1-u05-l03",
                            "title": examples.LESSON_TITLE,
                            "role": "core",
                            "position": 2,
                            "estimatedMinutes": 30,
                            "status": "not_started",
                            "teaches": [examples.GRAMMAR_POINT, examples.WORD],
                            "buildsOn": [
                                {
                                    "item": {
                                        "key": "fx:grammar:article-indefinite",
                                        "kind": "grammar_point",
                                        "label": {"tl": "Fixture grammar point two", "en": "Fixture grammar point two in English"},
                                    },
                                    "weight": "core",
                                    "taughtIn": {
                                        "key": "fx:lesson:a1-u05-l02",
                                        "type": "lesson",
                                        "title": {"tl": "Fixture lesson two", "en": "Fixture lesson two in English"},
                                    },
                                }
                            ],
                            "returnsIn": [
                                {
                                    "key": "fx:unit:a1-u06",
                                    "type": "unit",
                                    "title": {"tl": "Fixture unit six", "en": "Fixture unit six in English"},
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    )

    key: str
    title: Bilingual
    level: Level | None
    estimatedMinutes: int | None
    canDos: list[CanDo]
    lessons: list[UnitLesson] = Field(description="In unit order. The role tells the core lessons from the others in the theme")


# --- the lesson


class Token(BaseModel):
    """A word in a transcript line, with its timing and the items it belongs to (catalogue_alignment_token_v). The
    learner can open the word card of a word with an item key. When the G switch is on, the grammar point of each word
    is shown. The pack's tokens have no character range, so the importer finds each one by looking for surface in the
    line's text, in order."""

    no: int
    surface: str
    start: int = Field(description="Where the word starts in the line's tl text, in Unicode code points")
    end: int = Field(description="Where the word ends in the line's tl text, in Unicode code points")
    startMs: int
    endMs: int
    itemKey: str | None = Field(description="The word's item, for its word card, or null")
    grammarKey: str | None = Field(description="The grammar point the word shows, for the G switch, or null")


class TranscriptLine(BaseModel):
    no: int
    startMs: int
    endMs: int
    speaker: str | None
    tl: str
    en: str | None
    tokens: list[Token] = Field(description="The words of the line, in order. Empty when the pack has no word timings")


class MediaContent(BaseModel):
    """Watch or listen (scene video, graded story, listen and do), in one of the three variants of story E15-016."""

    kind: Literal["media"]
    variant: Literal["library_clip", "audio_with_photos", "recording"] = Field(
        description="A clip from the library, audio with photos, or a recording made for the lesson"
    )
    media: MediaRef
    photos: list[MediaRef] = Field(description="The photos shown with the audio, in order. Empty for the other variants")
    speakers: list[Speaker] = Field(description="Who speaks, with their variety, for the label beside the player")
    transcript: list[TranscriptLine] = Field(description="The captions and the transcript. Captions are on by default")


class RuleCardContent(BaseModel):
    """A rule card. The card itself is read with getRuleCard."""

    kind: Literal["rule_card"]
    grammarKey: str


class LaterContent(BaseModel):
    """An activity type that the player does not show yet in M1, such as a role-play. The player shows that it comes
    later, and the learner can go on."""

    kind: Literal["later"]


ActivityContent = Annotated[
    MediaContent | RuleCardContent | TypedContent | ChoiceContent | RetrievalContent | LaterContent,
    Field(discriminator="kind"),
]


class Activity(BaseModel):
    id: str = Field(description="The activity's id in the lesson file, used in the lesson run paths")
    type: ActivityType = Field(description="The activity type (catalogue_activity_type in contracts/db/seed.sql)")
    position: int = Field(description="The activity's place in the lesson, from 0")
    prompt: Prompt | None = Field(description="The instruction for the activity")
    items: list[str] = Field(
        description="The keys of the items the activity uses, sorted. An item hidden on a card of the lesson has its opaque key here "
        "(decision record 0010). That is the word of a recall card, and a word or chunk that the learner types in a gap"
    )
    productionTargets: list[str] = Field(
        description="The keys of the items the learner has to produce, sorted. An item hidden on a card of the lesson has its opaque "
        "key here, as in items"
    )
    content: ActivityContent


class Step(BaseModel):
    step: LessonStep
    activities: list[Activity]


class ExposureOnly(BaseModel):
    item: ItemRef
    taughtIn: NodeRef


class Lesson(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "fx:lesson:a1-u05-l03",
                    "title": examples.LESSON_TITLE,
                    "level": "a1",
                    "unit": examples.UNIT,
                    "role": "core",
                    "estimatedMinutes": 30,
                    "teaches": [examples.GRAMMAR_POINT],
                    "preteach": [
                        {"key": "fx:lexeme:hallo", "kind": "lexeme", "label": {"tl": "fixture word two", "en": "Fixture gloss two"}}
                    ],
                    "buildsOn": [],
                    "exposureOnly": [],
                    "recapOf": "fx:lesson:a1-u05-l02",
                    "returnsIn": [],
                    "steps": [
                        {
                            "step": "input",
                            "activities": [
                                {
                                    "id": "listen-fixture",
                                    "type": "graded_story",
                                    "position": 0,
                                    "prompt": {"tl": "Fixture instruction.", "en": "Fixture instruction in English."},
                                    "items": ["fx:lexeme:hallo"],
                                    "productionTargets": [],
                                    "content": {
                                        "kind": "media",
                                        "variant": "recording",
                                        "media": examples.AUDIO,
                                        "photos": [],
                                        "speakers": [examples.SPEAKER],
                                        "transcript": [
                                            {
                                                "no": 1,
                                                "startMs": 0,
                                                "endMs": 1800,
                                                "speaker": "A",
                                                "tl": "Fixture line one.",
                                                "en": "Fixture line one in English.",
                                                "tokens": [
                                                    {
                                                        "no": 1,
                                                        "surface": "Fixture",
                                                        "start": 0,
                                                        "end": 7,
                                                        "startMs": 0,
                                                        "endMs": 500,
                                                        "itemKey": "fx:lexeme:hallo",
                                                        "grammarKey": None,
                                                    }
                                                ],
                                            }
                                        ],
                                    },
                                }
                            ],
                        },
                        {
                            "step": "notice",
                            "activities": [
                                {
                                    "id": "rule-card",
                                    "type": "rule_card",
                                    "position": 1,
                                    "prompt": None,
                                    "items": ["fx:grammar:niet-geen"],
                                    "productionTargets": [],
                                    "content": {"kind": "rule_card", "grammarKey": "fx:grammar:niet-geen"},
                                }
                            ],
                        },
                        {
                            "step": "practise",
                            "activities": [
                                {
                                    "id": "fill-gap",
                                    "type": "cloze",
                                    "position": 2,
                                    "prompt": {"tl": "Fixture instruction.", "en": "Fixture instruction in English."},
                                    "items": ["fx:grammar:niet-geen", examples.RECALL_KEY],
                                    "productionTargets": ["fx:grammar:niet-geen", examples.RECALL_KEY],
                                    "content": examples.TYPED,
                                },
                                {
                                    "id": "choose-sentence",
                                    "type": "structured_input",
                                    "position": 3,
                                    "prompt": {"tl": None, "en": "Fixture choose the sentence that matches."},
                                    "items": ["fx:grammar:niet-geen"],
                                    "productionTargets": [],
                                    "content": examples.CHOICE,
                                },
                                {
                                    "id": "recall-word",
                                    "type": "retrieval_card",
                                    "position": 4,
                                    "prompt": None,
                                    "items": [examples.RECALL_KEY],
                                    "productionTargets": [examples.RECALL_KEY],
                                    "content": examples.RECALL,
                                },
                            ],
                        },
                        {
                            "step": "your-turn",
                            "activities": [
                                {
                                    "id": "market-role-play",
                                    "type": "role_play",
                                    "position": 5,
                                    "prompt": None,
                                    "items": ["fx:chunk:nodig-hebben"],
                                    "productionTargets": ["fx:chunk:nodig-hebben"],
                                    "content": {"kind": "later"},
                                }
                            ],
                        },
                    ],
                }
            ]
        }
    )

    key: str
    title: Bilingual
    level: Level
    unit: NodeRef
    role: LessonRole
    estimatedMinutes: int | None
    teaches: list[ItemRef] = Field(
        description="What the lesson teaches. An item hidden on a card of the lesson, which is the word of a recall card or a word or "
        "chunk typed in a gap, is left out of teaches, preteach, buildsOn and exposureOnly, so that the word is not named before the "
        "learner answers (decision record 0010). It is in newItems of the end-of-lesson summary"
    )
    preteach: list[ItemRef] = Field(description="Words taught just before the input")
    buildsOn: list[BuildsOn]
    exposureOnly: list[ExposureOnly] = Field(description="Items used here before they are taught. They are not asked for in this lesson")
    recapOf: str | None = Field(description="The lesson the warm-up reminds the learner of")
    returnsIn: list[NodeRef]
    steps: list[Step] = Field(description="The lesson's steps in order, each with its activities in order")


# --- the rule card

# What nh3 allows in rule-card HTML when the pack is built. These are the lists in franca.catalogue.rule_cards (story
# E03-002), and tests/test_rule_card_contract.py fails when the two differ.
RULE_CARD_HTML_TAGS = ("p", "br", "em", "strong", "code", "pre", "blockquote", "ul", "ol", "li", "a", "hr", "h3", "h4", "h5", "h6")
RULE_CARD_HTML_ATTRIBUTES = {"a": ("href",), "ol": ("start",)}
RULE_CARD_URL_SCHEMES = ("https",)


def rule_card_html_description() -> str:
    tags = ", ".join(f"<{tag}>" for tag in RULE_CARD_HTML_TAGS)
    attributes = " and ".join(f"{name} on <{tag}>" for tag, names in RULE_CARD_HTML_ATTRIBUTES.items() for name in names)
    schemes = ", ".join(f"{scheme}:" for scheme in RULE_CARD_URL_SCHEMES)
    return (
        "HTML, rendered from the pack's Markdown with markdown-it-py and sanitised with nh3 by the pack builder when the"
        f" pack is built (story E03-002), so the client has no Markdown parser. The elements allowed are {tags}. The"
        f" attributes allowed are {attributes}. A link keeps its address when it is an {schemes} address, and it has"
        ' rel="noopener noreferrer". Pictures, scripts, styles and comments are removed. The client inserts the HTML'
        " through a Trusted Types policy (decision record 0009)."
    )


RULE_CARD_HTML = rule_card_html_description()


def markdown_source(html_field: str) -> str:
    return (
        f"The Markdown source of {html_field}, kept for compatibility with the M1 contract (decision record 0004). It"
        f" will be removed when the API next changes version. Use {html_field} (decision record 0009)."
    )


class RuleOutcome(BaseModel):
    no: int = Field(description="The outcome's number, from 1")
    answer: EnglishFirst
    actionEn: str
    nextStepKey: str | None = Field(description="The step that follows this answer, or null when the rule ends here")


class RuleStep(BaseModel):
    key: str = Field(description="The step's item key, <rule key>#<step id>")
    position: int
    question: EnglishFirst
    outcomes: list[RuleOutcome]


class RuleExample(BaseModel):
    no: int
    tl: str
    en: str
    stepKey: str | None = Field(description="The step the example shows")
    worked: bool = Field(description="Shown as a worked example, step by step")
    focus: tuple[int, int] | None = Field(
        description="Start and end, in Unicode code points of tl, of the part the rule is about, for the grammar-focus underline. "
        "The start is the first code point of the part and the end is the one after it, counted from 0, so [8, 15] is 'example' in "
        "'Fixture example.' It is null when the example has no focus in the pack"
    )


class RuleException(BaseModel):
    no: int
    lexemeKey: str | None
    noteEn: str
    exampleTl: str | None


RuleType = Literal["decision", "formation", "spelling", "sound_spelling"]


class Rule(BaseModel):
    key: str
    type: RuleType
    title: Bilingual
    whyEnMd: str | None = Field(deprecated=True, description=markdown_source("whyEnHtml"))
    whyEnHtml: str | None = Field(description="Why the rule is as it is. " + RULE_CARD_HTML)
    steps: list[RuleStep]
    examples: list[RuleExample]
    exceptions: list[RuleException]


# The sections of an explanation, in the order of the explanation template.
ExplanationSection = Literal["concept", "elements", "how_it_works", "variations", "exceptions", "common_errors", "contrast_and_varieties"]


class Explanation(BaseModel):
    depth: Literal["short", "full", "technical"]
    section: ExplanationSection
    bodyEnMd: str = Field(deprecated=True, description=markdown_source("bodyEnHtml"))
    bodyTlMd: str | None = Field(deprecated=True, description=markdown_source("bodyTlHtml"))
    bodyEnHtml: str = Field(description="The section in English. " + RULE_CARD_HTML)
    bodyTlHtml: str | None = Field(description="The section in the course language, where there is one. " + RULE_CARD_HTML)


class RuleCard(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "grammar": examples.GRAMMAR_POINT,
                    "level": "a1",
                    "defaultDepth": "full",
                    "explanations": [
                        {
                            "depth": "short",
                            "section": "concept",
                            "bodyEnMd": "Fixture explanation with **emphasis**.",
                            "bodyTlMd": None,
                            "bodyEnHtml": "<p>Fixture explanation with <strong>emphasis</strong>.</p>\n",
                            "bodyTlHtml": None,
                        },
                        {
                            "depth": "full",
                            "section": "common_errors",
                            "bodyEnMd": "- Fixture common error.",
                            "bodyTlMd": "Fixture list in the target language.",
                            "bodyEnHtml": "<ul>\n<li>Fixture common error.</li>\n</ul>\n",
                            "bodyTlHtml": "<p>Fixture list in the target language.</p>\n",
                        },
                    ],
                    "rules": [
                        {
                            "key": "fx:grammar:niet-geen-rule",
                            "type": "decision",
                            "title": {"tl": "Fixture rule", "en": "Fixture rule in English"},
                            "whyEnMd": "Fixture reason.",
                            "whyEnHtml": "<p>Fixture reason.</p>\n",
                            "steps": [
                                {
                                    "key": "fx:grammar:niet-geen-rule#ng-1",
                                    "position": 1,
                                    "question": {"en": "Fixture step question?", "tl": "Fixture step question in the course language?"},
                                    "outcomes": [
                                        {"no": 1, "answer": {"en": "Yes", "tl": None}, "actionEn": "Fixture action.", "nextStepKey": None},
                                        {
                                            "no": 2,
                                            "answer": {"en": "No", "tl": None},
                                            "actionEn": "Fixture action for the next step.",
                                            "nextStepKey": "fx:grammar:niet-geen-rule#ng-2",
                                        },
                                    ],
                                }
                            ],
                            "examples": [
                                {
                                    "no": 1,
                                    "tl": "Fixture example.",
                                    "en": "Fixture example in English.",
                                    "stepKey": "fx:grammar:niet-geen-rule#ng-1",
                                    "worked": True,
                                    "focus": [8, 15],
                                }
                            ],
                            "exceptions": [
                                {
                                    "no": 1,
                                    "lexemeKey": "fx:lexeme:zakje",
                                    "noteEn": "Fixture exception note.",
                                    "exampleTl": "Fixture exception example.",
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    )

    grammar: ItemRef
    level: Level | None
    defaultDepth: Literal["short", "full", "technical"] = Field(description="The depth the learner chose for the course")
    explanations: list[Explanation] = Field(
        description="The sections at the three depths, so that the depth can be changed without a request"
    )
    rules: list[Rule]


# --- the word card


class Pronunciation(BaseModel):
    variety: str
    ipa: str | None = Field(description="The phonemic transcription")
    audio: MediaRef | None


class Sense(BaseModel):
    key: str
    no: int
    glossEn: str
    definitionTl: str | None
    # The attribute is called register_ because BaseModel has a method called register. The field is register in JSON.
    register_: Literal["neutral", "informal", "formal", "vulgar", "dated", "technical"] = Field(alias="register")
    variety: str | None = Field(description="The variety the sense belongs to, when it is not used everywhere")
    pictures: list[MediaRef]


class ReviewState(BaseModel):
    inReview: bool = Field(description="Whether the learner has a review card for the word")
    state: CardState | None
    dueAt: Timestamp | None


class WordCard(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "fx:lexeme:zakje",
                    "lemma": "fixture word",
                    "wordClass": "NOUN",
                    "features": {"Gender": ["Neut"]},
                    "pronunciations": [{"variety": "fx-north", "ipa": "fixture", "audio": examples.AUDIO}],
                    "senses": [
                        {
                            "key": "fx:lexeme:zakje#1",
                            "no": 1,
                            "glossEn": "Fixture gloss",
                            "definitionTl": None,
                            "register": "neutral",
                            "variety": None,
                            "pictures": [examples.PICTURE],
                        }
                    ],
                    "article": "fixture article",
                    "varietyNote": {"en": "Fixture note on the varieties.", "tl": None},
                    "review": {"inReview": False, "state": None, "dueAt": None},
                }
            ]
        }
    )

    key: str
    lemma: str
    wordClass: str = Field(description="The Universal Dependencies part of speech, such as NOUN")
    features: dict[str, list[str]] = Field(description="Grammatical features with Universal Dependencies names, such as Gender")
    pronunciations: list[Pronunciation]
    senses: list[Sense]
    article: str | None = Field(description="The article that goes with a noun, where the language has one, or null")
    varietyNote: EnglishFirst | None = Field(description="A note on how the word differs between varieties, or null")
    review: ReviewState


# --- the pack's interface text


class GlossaryTerm(BaseModel):
    key: str
    termTl: str
    termEn: str
    explanationEn: str
    explanationTl: str | None


class ElementName(BaseModel):
    tl: str | None = Field(description="The name in the course language, from the pack, or null when the pack has none")
    en: str = Field(description="The English name, used when tl is null and for the EN layer")


class InterfaceText(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "language": "fx",
                    "packVersion": "0.1.0",
                    "elementNames": {
                        "hint": {"tl": "Fixture name one", "en": "Hint"},
                        "step_by_step": {"tl": "Fixture name two", "en": "Step by step"},
                        "lookups": {"tl": None, "en": "Looked up"},
                    },
                    "messages": {"lesson.begin": "Fixture begin"},
                    "glossary": [
                        {
                            "key": "article",
                            "termTl": "Fixture term",
                            "termEn": "article",
                            "explanationEn": "Fixture explanation.",
                            "explanationTl": None,
                        }
                    ],
                }
            ]
        }
    )

    language: str
    packVersion: str
    elementNames: dict[UiElement, ElementName] = Field(
        description="The name of each interface element the app has (catalogue_ui_element), by element key, from the pack's ui.yaml. "
        "Components show these names and have none written into them (story E13-011)"
    )
    messages: dict[str, str] = Field(description="Interface messages in the course language (ICU MessageFormat), by message key")
    glossary: list[GlossaryTerm]


# --- lookups


class LookupIn(BaseModel):
    lookupUuid: Uuid
    itemKey: str | None = Field(default=None, pattern=ITEM_KEY_PATTERN, max_length=139, description="The item looked up, when it is known")
    text: str | None = Field(default=None, min_length=1, max_length=300, description="The text looked up, when there is no item for it")
    source: Literal["en_mark", "word_card", "dictionary", "library"]
    runUuid: Uuid | None = Field(
        default=None, description="The learner's lesson run the lookup was made in. Another learner's run is refused with 404"
    )
    lookedUpAt: Timestamp


# --- pack versions


class PackVersionOut(BaseModel):
    language: str
    version: str
    status: Literal["importing", "active", "retired", "failed"]
    distribution: Literal["private", "shareable"]
    builtAt: Timestamp
    importedAt: Timestamp
    activatedAt: Timestamp | None
    retiredAt: Timestamp | None


class PackVersionList(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "versions": [
                        {
                            "language": "fx",
                            "version": "0.1.0",
                            "status": "active",
                            "distribution": "private",
                            "builtAt": "2026-12-01T07:00:00.000Z",
                            "importedAt": "2026-12-01T07:05:00.000Z",
                            "activatedAt": "2026-12-01T07:05:02.000Z",
                            "retiredAt": None,
                        }
                    ]
                }
            ]
        }
    )

    versions: list[PackVersionOut] = Field(description="Newest first")


# --- the answers of the course routes, from the active pack version (story E04-002)

STEP_ORDER: tuple[str, ...] = get_args(LessonStep)
# The node types that getUnitOverview gives: a unit, or a domain module, which has lessons in the same way.
UNIT_TYPES = ("unit", "module")
NO_COURSE = "There is no course in this language"


def open_course_or_404(session: Session, language: str) -> catalogue.Course:
    """The course of the language. A language whose pack has no active version is answered with 404."""
    course = catalogue.open_course(session, language)
    if course is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_COURSE)
    return course


def node_status(progress: Mapping[int, study.NodeProgress], node_id: int) -> NodeStatus:
    return progress.get(node_id, "not_started")


def tree_order(nodes: Iterable[catalogue.CourseNode]) -> dict[int, int]:
    """The place of each course node when the tree is read from the top, parents before their children and siblings
    in position order. Nodes are given in position order."""
    children: dict[int | None, list[catalogue.CourseNode]] = defaultdict(list)
    for node in nodes:
        children[node.parent_item_id].append(node)
    order: dict[int, int] = {}
    waiting = list(reversed(children[None]))
    while waiting:
        node = waiting.pop()
        if node.item_id in order:
            continue
        order[node.item_id] = len(order)
        waiting += reversed(children[node.item_id])
    return order


@dataclass
class CourseLinks:
    """What the unit overview and the lesson need to name items and course nodes: the nodes of the version with their
    keys and place in the tree, the labels of the items, and the lessons that teach each item."""

    nodes: dict[int, catalogue.CourseNode]
    keys: dict[int, str]
    order: dict[int, int]
    labels: dict[int, catalogue.ItemLabel]
    teaching: dict[int, list[int]]

    @classmethod
    def read(cls, course: catalogue.Course, items: Iterable[catalogue.LessonItem], other_items: Iterable[int] = ()) -> CourseLinks:
        all_nodes = course.nodes()
        items = list(items)
        item_ids = {item.item_id for item in items} | set(other_items)
        built_on = {item.item_id for item in items if item.relation == "builds_on"}
        return cls(
            nodes={node.item_id: node for node in all_nodes},
            keys=course.keys(node.item_id for node in all_nodes),
            order=tree_order(all_nodes),
            labels=course.labels(item_ids),
            teaching=course.lessons_teaching(built_on),
        )

    def item_ref(self, item_id: int) -> ItemRef | None:
        """The item with its label, or None when the version does not describe it."""
        label = self.labels.get(item_id)
        if label is None:
            return None
        return ItemRef(key=label.key, kind=cast(ItemKind, label.kind), label=Bilingual(tl=label.tl, en=label.en))

    def node_ref(self, node_id: int | None) -> NodeRef | None:
        node = self.nodes.get(node_id) if node_id is not None else None
        if node is None:
            return None
        return NodeRef(
            key=self.keys[node.item_id], type=cast(NodeType, node.node_type), title=Bilingual(tl=node.title_tl, en=node.title_en)
        )

    def first_in_tree(self, node_ids: Iterable[int]) -> int | None:
        return min(node_ids, key=lambda node_id: (self.order.get(node_id, len(self.order)), node_id), default=None)

    def taught_in(self, item: catalogue.LessonItem) -> NodeRef | None:
        """Where an item that a lesson uses is taught: the node the lesson file names, or else the first lesson in the
        tree that teaches it."""
        if item.taught_in_item_id is not None:
            return self.node_ref(item.taught_in_item_id)
        return self.node_ref(self.first_in_tree(self.teaching.get(item.item_id, [])))

    def refs(self, items: Iterable[catalogue.LessonItem], relation: str) -> list[ItemRef]:
        return [ref for item in items if item.relation == relation and (ref := self.item_ref(item.item_id)) is not None]

    def builds_on(self, items: Iterable[catalogue.LessonItem]) -> list[BuildsOn]:
        found = []
        for item in items:
            ref = self.item_ref(item.item_id) if item.relation == "builds_on" else None
            if ref is not None:
                weight = cast(Literal["core", "support"], item.weight)
                found.append(BuildsOn(item=ref, weight=weight, taughtIn=self.taught_in(item)))
        return found

    def exposure_only(self, items: Iterable[catalogue.LessonItem]) -> list[ExposureOnly]:
        found = []
        for item in items:
            ref = self.item_ref(item.item_id) if item.relation == "exposure_only" else None
            taught_in = self.taught_in(item) if ref is not None else None
            if ref is not None and taught_in is not None:
                found.append(ExposureOnly(item=ref, taughtIn=taught_in))
        return found

    def returns_in(self, returns: Iterable[catalogue.LessonReturn]) -> list[NodeRef]:
        node_ids = sorted(
            {r.node_item_id for r in returns}, key=lambda node_id: (self.order.get(node_id, len(self.order)), self.keys.get(node_id, ""))
        )
        return [ref for node_id in node_ids if (ref := self.node_ref(node_id)) is not None]

    def level_of(self, node: catalogue.CourseNode) -> str | None:
        """The node's level, or the level of the nearest node above it that has one."""
        seen: set[int] = set()
        current: catalogue.CourseNode | None = node
        while current is not None and current.item_id not in seen:
            if current.level is not None:
                return current.level
            seen.add(current.item_id)
            current = self.nodes.get(current.parent_item_id) if current.parent_item_id is not None else None
        return None


def course_tree(course: catalogue.Course, progress: Mapping[int, study.NodeProgress]) -> CourseTree:
    nodes = course.nodes()
    keys = course.keys(node.item_id for node in nodes)
    children: dict[int | None, list[catalogue.CourseNode]] = defaultdict(list)
    for node in nodes:
        children[node.parent_item_id].append(node)

    def tree_node(node: catalogue.CourseNode) -> TreeNode:
        # Only nodes below a top node are reached, so a parent loop in the rows cannot make this go round for ever.
        return TreeNode(
            key=keys[node.item_id],
            type=cast(NodeType, node.node_type),
            title=Bilingual(tl=node.title_tl, en=node.title_en),
            level=cast(Level | None, node.level),
            position=node.position,
            estimatedMinutes=node.estimated_minutes,
            role=cast(LessonRole | None, node.lesson_role),
            status=node_status(progress, node.item_id),
            children=[tree_node(child) for child in children[node.item_id]],
        )

    return CourseTree(
        language=course.pack.language, packVersion=course.version.version, levels=[tree_node(node) for node in children[None]]
    )


def lessons_in_unit_order(course: catalogue.Course) -> list[catalogue.CourseNode]:
    """The lessons of the course in unit order: the order of the course tree read from the top, so that the lessons of
    a unit come before those of the next unit, and the lessons of a unit are in position order. A lesson with no unit
    or domain module above it is left out, because it cannot be opened (lesson_content)."""
    nodes = course.nodes()
    by_id = {node.item_id: node for node in nodes}
    order = tree_order(nodes)
    lessons = [
        node
        for node in nodes
        if node.node_type == "lesson"
        and node.item_id in order
        and node.parent_item_id in by_id
        and by_id[node.parent_item_id].node_type in UNIT_TYPES
    ]
    return sorted(lessons, key=lambda node: order[node.item_id])


def up_next(course: catalogue.Course, progress: study.LessonProgress) -> UpNext:
    """The answer of getUpNext for the progress, with the lesson's unit, by the rule in franca.study."""
    lessons = lessons_in_unit_order(course)
    choice = study.up_next([lesson.item_id for lesson in lessons], progress)
    lesson = next((node for node in lessons if node.item_id == choice.lesson_item_id), None)
    if lesson is None or lesson.parent_item_id is None:
        return UpNext(lesson=None, reason="finished")
    unit = course.nodes_by_id([lesson.parent_item_id])[lesson.parent_item_id]
    keys = course.keys([lesson.item_id, unit.item_id])
    return UpNext(
        lesson=UpNextLesson(
            key=keys[lesson.item_id],
            title=Bilingual(tl=lesson.title_tl, en=lesson.title_en),
            unit=NodeRef(key=keys[unit.item_id], type=cast(NodeType, unit.node_type), title=Bilingual(tl=unit.title_tl, en=unit.title_en)),
            estimatedMinutes=lesson.estimated_minutes,
            runUuid=choice.run_uuid,
        ),
        reason=choice.reason,
    )


def unit_overview(course: catalogue.Course, unit: catalogue.CourseNode, progress: Mapping[int, study.NodeProgress]) -> UnitOverview:
    lessons = [node for node in course.nodes() if node.parent_item_id == unit.item_id and node.node_type == "lesson"]
    lesson_ids = [lesson.item_id for lesson in lessons]
    items = course.lesson_items(lesson_ids)
    links = CourseLinks.read(course, items)
    items_of: dict[int, list[catalogue.LessonItem]] = defaultdict(list)
    for item in items:
        items_of[item.lesson_item_id].append(item)
    returns_of: dict[int, list[catalogue.LessonReturn]] = defaultdict(list)
    for lesson_return in course.lesson_returns(lesson_ids):
        returns_of[lesson_return.lesson_item_id].append(lesson_return)
    return UnitOverview(
        key=links.keys[unit.item_id],
        title=Bilingual(tl=unit.title_tl, en=unit.title_en),
        level=cast(Level | None, links.level_of(unit)),
        estimatedMinutes=unit.estimated_minutes,
        canDos=[
            CanDo(key=key, text=EnglishFirst(en=can_do.descriptor_en, tl=can_do.descriptor_tl))
            for key, can_do in course.can_dos(unit.item_id)
        ],
        lessons=[
            UnitLesson(
                key=links.keys[lesson.item_id],
                title=Bilingual(tl=lesson.title_tl, en=lesson.title_en),
                role=cast(LessonRole, lesson.lesson_role),
                position=lesson.position,
                estimatedMinutes=lesson.estimated_minutes,
                status=node_status(progress, lesson.item_id),
                teaches=links.refs(items_of[lesson.item_id], "teaches"),
                buildsOn=links.builds_on(items_of[lesson.item_id]),
                returnsIn=links.returns_in(returns_of[lesson.item_id]),
            )
            for lesson in lessons
        ],
    )


def help_rungs(help_fields: Mapping[str, Any]) -> list[Rung]:
    """The help ladder rungs of a gap or a choice (story E07-008): the hint when the pack has one, step by step when
    the pack gives the path through the rule, and the answer."""
    rungs: list[Rung] = []
    if help_fields.get("hint"):
        rungs.append(1)
    if help_fields.get("steps"):
        rungs.append(2)
    rungs.append(3)
    return rungs


def answer_slots(payload: Mapping[str, Any]) -> list[AnswerSlot]:
    gaps = sorted(payload.get("answers", []), key=lambda gap: gap.get("slot", 0))
    return [AnswerSlot(slot=gap.get("slot", 0), rungs=help_rungs(gap)) for gap in gaps]


def placed_words(text: str, tokens: Iterable[catalogue.AlignmentToken], keys: Mapping[int, str]) -> list[Token]:
    """The timed words of a line with their place in its text. The pack's word timings have no character range, so
    each word is looked for in the text after the word before it (decision record 0004). A word that is not found is
    left out."""
    words = []
    cursor = 0
    for token in tokens:
        start = text.find(token.surface, cursor)
        if start < 0:
            continue
        cursor = start + len(token.surface)
        words.append(
            Token(
                no=token.token_no,
                surface=token.surface,
                start=start,
                end=cursor,
                startMs=token.start_ms,
                endMs=token.end_ms,
                itemKey=keys.get(token.item_id) if token.item_id is not None else None,
                grammarKey=keys.get(token.grammar_item_id) if token.grammar_item_id is not None else None,
            )
        )
    return words


def speaker_of(info: catalogue.SpeakerInfo) -> Speaker:
    return Speaker(
        name=info.name, variety=info.variety_code, varietyName=info.variety_name, voice=cast(Literal["recorded", "synthetic"], info.voice)
    )


@dataclass
class LessonReader:
    """Builds the content of a lesson's activities. Media links are signed with the time of the request."""

    course: catalogue.Course
    signer: MediaLinks
    now: datetime

    def media_ref(self, asset: catalogue.MediaAsset, alt: Prompt | None = None, speaker: Speaker | None = None) -> MediaRef:
        link = self.signer.sign(asset.sha256, self.now)
        return MediaRef(
            sha256=asset.sha256,
            mime=asset.mime,
            url=link.url,
            expiresAt=link.expires_at,
            durationMs=asset.duration_ms,
            width=asset.width,
            height=asset.height,
            alt=alt,
            speaker=speaker,
        )

    def activities(self, rows: list[catalogue.Activity]) -> list[Step]:
        uses = self.course.activity_uses([row.item_id for row in rows])
        hashes = [row.media_sha256 for row in rows] + [sha256 for row in rows for sha256 in (row.payload or {}).get("photos", [])]
        media = self.course.media(hashes)
        recordings = [row.media_sha256 for row in rows if row.media_sha256 is not None and row.media_sha256 in media]
        transcripts = self.course.transcripts(recordings)
        words = self.course.words_of_lines(recordings)
        word_items = [token.item_id for line in words.values() for token in line] + [
            token.grammar_item_id for line in words.values() for token in line
        ]
        keys = self.course.keys(
            [row.item_id for row in rows] + [row.grammar_item_id for row in rows] + [use.item_id for use in uses] + word_items
        )
        speakers = self.course.speakers(key for row in rows for key in (row.payload or {}).get("speakers", []))
        uses_of: dict[int, list[catalogue.ActivityUse]] = defaultdict(list)
        for use in uses:
            uses_of[use.activity_item_id].append(use)

        steps: dict[str, list[Activity]] = defaultdict(list)
        for row in rows:
            if row.step is None:
                continue  # an activity outside the lesson steps, such as a review exercise
            used = uses_of[row.item_id]
            targets = sorted(keys[use.item_id] for use in used if use.production_target)
            content = self.content(row, keys, targets, media, transcripts, words, speakers)
            steps[row.step].append(
                Activity(
                    id=keys[row.item_id].partition("#")[2],
                    type=cast(ActivityType, row.activity_type),
                    position=row.position,
                    prompt=Prompt(tl=row.prompt_tl, en=row.prompt_en) if row.prompt_tl or row.prompt_en else None,
                    items=sorted(keys[use.item_id] for use in used),
                    productionTargets=targets,
                    content=content,
                )
            )
        return [Step(step=cast(LessonStep, step), activities=steps[step]) for step in STEP_ORDER if steps[step]]

    def content(
        self,
        row: catalogue.Activity,
        keys: Mapping[int, str],
        targets: list[str],
        media: Mapping[str, catalogue.MediaAsset],
        transcripts: Mapping[str, list[catalogue.TranscriptLine]],
        words: Mapping[tuple[str, int], list[catalogue.AlignmentToken]],
        speakers: Mapping[str, catalogue.SpeakerInfo],
    ) -> RuleCardContent | MediaContent | TypedContent | ChoiceContent | RetrievalContent | LaterContent:
        """The content of an activity, from its type, its media and the fields in its payload. An activity that the
        player does not show in M1, such as a role-play or a story without a recording, comes later."""
        payload: dict[str, Any] = row.payload or {}
        if row.activity_type == "rule_card" and row.grammar_item_id is not None:
            return RuleCardContent(kind="rule_card", grammarKey=keys[row.grammar_item_id])
        if row.media_sha256 is not None and row.media_sha256 in media:
            who = [speaker_of(speakers[key]) for key in payload.get("speakers", []) if key in speakers]
            lines = transcripts.get(row.media_sha256, [])
            return MediaContent(
                kind="media",
                variant=payload.get("variant", "recording"),
                media=self.media_ref(media[row.media_sha256], speaker=who[0] if len(who) == 1 else None),
                photos=[self.media_ref(media[sha256]) for sha256 in payload.get("photos", []) if sha256 in media],
                speakers=who,
                transcript=[
                    TranscriptLine(
                        no=line.line_no,
                        startMs=line.start_ms,
                        endMs=line.end_ms,
                        speaker=line.speaker_label,
                        tl=line.text_tl,
                        en=line.text_en,
                        tokens=placed_words(line.text_tl, words.get((line.media_sha256, line.line_no), []), keys),
                    )
                    for line in lines
                ],
            )
        if "segments" in payload:
            return TypedContent(
                kind="typed",
                segments=[Segment(text=part.get("text"), slot=part.get("slot")) for part in payload["segments"]],
                en=payload.get("en"),
                slots=answer_slots(payload),
            )
        if "options" in payload:
            # The options are given without the fields that say which are right, or the feedback on them.
            return ChoiceContent(
                kind="choice",
                options=[
                    ChoiceOption(no=no, text=Prompt(tl=option.get("tl"), en=option.get("en")))
                    for no, option in enumerate(payload["options"])
                ],
                multiple=bool(payload.get("multiple", False)),
                rungs=help_rungs(payload.get("help", {})),
            )
        if "direction" in payload:
            return self.retrieval(payload, targets)
        return LaterContent(kind="later")

    def retrieval(self, payload: Mapping[str, Any], targets: list[str]) -> RetrievalContent | LaterContent:
        """A retrieval card for the word the learner has to produce: the first production target that is a word or a
        chunk. The cue is the English for recall and the word for recognition, so that the answer is not in the cue."""
        for target in targets:
            item_id = self.course.item_id(target)
            words = self.course.cue_words(item_id) if item_id is not None else None
            if item_id is not None and words is not None:
                return self.retrieval_card(payload, target, item_id, words)
        return LaterContent(kind="later")

    def retrieval_card(self, payload: Mapping[str, Any], target: str, item_id: int, words: tuple[str, str]) -> RetrievalContent:
        direction = cast(Literal["recall", "recognise"], payload["direction"])
        word_media = self.course.word_media(item_id)
        hashes = [
            word_media.picture.image_sha256 if word_media.picture else None,
            word_media.recording.audio_sha256 if word_media.recording else None,
        ]
        media = self.course.media(hashes)
        picture = audio = None
        recall = direction == "recall"
        if word_media.picture is not None and word_media.picture.image_sha256 in media:
            # The description in the course language could name the word, so a recall card has the English alone.
            alt = Prompt(tl=None if recall else word_media.picture.alt_tl, en=word_media.picture.alt_en)
            picture = self.media_ref(media[word_media.picture.image_sha256], alt=alt)
        # The recording of the word is the answer of a recall card. It comes with the result of the answer.
        if not recall and word_media.recording is not None and word_media.recording.audio_sha256 in media:
            speaker = speaker_of(word_media.speaker) if word_media.speaker else None
            audio = self.media_ref(media[word_media.recording.audio_sha256], speaker=speaker)
        tl, en = words
        return RetrievalContent(
            kind="retrieval",
            itemKey=target,
            direction=direction,
            cue=Prompt(tl=None, en=en) if recall else Prompt(tl=tl, en=None),
            picture=picture,
            audio=audio,
            slots=answer_slots(payload) or [AnswerSlot(slot=0, rungs=[3])],
        )


def recalled_items(steps: Iterable[Step]) -> set[str]:
    """The items that the recall cards of a lesson ask for."""
    return {
        activity.content.itemKey
        for step in steps
        for activity in step.activities
        if isinstance(activity.content, RetrievalContent) and activity.content.direction == "recall"
    }


def gap_targets(steps: Iterable[Step]) -> set[str]:
    """The production targets of the activities with gaps, such as a cloze. A word or chunk that the learner has to
    produce in such an activity is typed in a gap, so it is the answer of a gap (story E04-008)."""
    return {
        target
        for step in steps
        for activity in step.activities
        if isinstance(activity.content, TypedContent) and any(segment.slot is not None for segment in activity.content.segments)
        for target in activity.productionTargets
    }


def without_hidden_answers(lesson: Lesson, hidden: set[str], opaque_key: Callable[[str], str]) -> Lesson:
    """The lesson with no item key or label of an item hidden on a card of the lesson (decision record 0010): the word
    of a recall card, or a word or chunk typed in a gap. In the activities, such an item is named by its opaque key, a
    recognition card for it included, and the lists of keys are sorted again, so that the place of the opaque key does
    not show where the word comes in the alphabet. The item is left out of the lists of items that the lesson teaches,
    preteaches, builds on or uses before it is taught. The transcripts are not changed, because a word in the input is
    there to be read."""
    if not hidden:
        return lesson

    def named(item_keys: Iterable[str]) -> list[str]:
        return sorted(opaque_key(key) if key in hidden else key for key in item_keys)

    def activity(found: Activity) -> Activity:
        content = found.content
        if isinstance(content, RetrievalContent) and content.itemKey in hidden:
            content = content.model_copy(update={"itemKey": opaque_key(content.itemKey)})
        return found.model_copy(
            update={"items": named(found.items), "productionTargets": named(found.productionTargets), "content": content}
        )

    return lesson.model_copy(
        update={
            "teaches": [ref for ref in lesson.teaches if ref.key not in hidden],
            "preteach": [ref for ref in lesson.preteach if ref.key not in hidden],
            "buildsOn": [entry for entry in lesson.buildsOn if entry.item.key not in hidden],
            "exposureOnly": [entry for entry in lesson.exposureOnly if entry.item.key not in hidden],
            "steps": [step.model_copy(update={"activities": [activity(found) for found in step.activities]}) for step in lesson.steps],
        }
    )


def lesson_content(
    course: catalogue.Course, node: catalogue.CourseNode, signer: MediaLinks, now: datetime, opaque_key: Callable[[str], str]
) -> Lesson:
    items = course.lesson_items([node.item_id])
    lesson = course.lesson(node.item_id)
    recap_of = lesson.recap_of_item_id if lesson is not None else None
    links = CourseLinks.read(course, items, [recap_of] if recap_of is not None else [])
    unit = links.node_ref(node.parent_item_id)
    level = links.level_of(node)
    if unit is None or level is None:
        # The pack builder refuses a lesson without a unit, so this is a pack that was not built by it.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The course has no such lesson")
    reader = LessonReader(course, signer, now)
    content = Lesson(
        key=links.keys[node.item_id],
        title=Bilingual(tl=node.title_tl, en=node.title_en),
        level=cast(Level, level),
        unit=unit,
        role=cast(LessonRole, node.lesson_role),
        estimatedMinutes=node.estimated_minutes,
        teaches=links.refs(items, "teaches"),
        preteach=links.refs(items, "preteach"),
        buildsOn=links.builds_on(items),
        exposureOnly=links.exposure_only(items),
        recapOf=links.keys.get(recap_of) if recap_of is not None else None,
        returnsIn=links.returns_in(course.lesson_returns([node.item_id])),
        steps=reader.activities(course.activities(node.item_id)),
    )
    # A grammar point that is a production target of a gap keeps its key: the key names the rule, which the rule card
    # of the lesson shows, and the rule card is opened by it.
    hidden = recalled_items(content.steps) | course.word_keys(gap_targets(content.steps))
    return without_hidden_answers(content, hidden, opaque_key)


# --- the rule card (story E15-004)

DEPTH_ORDER: tuple[str, ...] = get_args(RuleDepth)
SECTION_ORDER: tuple[str, ...] = get_args(ExplanationSection)


def explanation_order(row: catalogue.Explanation) -> tuple[int, int]:
    return DEPTH_ORDER.index(row.depth), SECTION_ORDER.index(row.section)


def focus_of(example: catalogue.RuleExample) -> tuple[int, int] | None:
    """The start and end of the example's focus, or None when it has none. The database has both or neither."""
    if example.focus_start is None or example.focus_end is None:
        return None
    return example.focus_start, example.focus_end


def rule_card_content(rows: catalogue.RuleCardRows, default_depth: RuleDepth) -> RuleCard:
    """The rule card from the rows of the active pack version. The HTML fields are sent as the pack builder stored
    them (decision record 0009). They are not rendered or cleaned again. No HTML is made from other text."""
    keys = rows.keys
    outcomes_of: dict[int, list[RuleOutcome]] = defaultdict(list)
    for outcome in rows.outcomes:
        outcomes_of[outcome.step_item_id].append(
            RuleOutcome(
                no=outcome.outcome_no,
                answer=EnglishFirst(en=outcome.answer_en, tl=outcome.answer_tl),
                actionEn=outcome.action_en,
                nextStepKey=keys[outcome.next_step_item_id] if outcome.next_step_item_id is not None else None,
            )
        )
    steps_of: dict[int, list[RuleStep]] = defaultdict(list)
    for step in rows.steps:
        steps_of[step.rule_item_id].append(
            RuleStep(
                key=keys[step.item_id],
                position=step.position,
                question=EnglishFirst(en=step.question_en, tl=step.question_tl),
                outcomes=outcomes_of[step.item_id],
            )
        )
    examples_of: dict[int, list[RuleExample]] = defaultdict(list)
    for example in rows.examples:
        examples_of[example.rule_item_id].append(
            RuleExample(
                no=example.example_no,
                tl=example.text_tl,
                en=example.text_en,
                stepKey=keys[example.step_item_id] if example.step_item_id is not None else None,
                worked=example.worked,
                focus=focus_of(example),
            )
        )
    exceptions_of: dict[int, list[RuleException]] = defaultdict(list)
    for exception in rows.exceptions:
        exceptions_of[exception.rule_item_id].append(
            RuleException(
                no=exception.exception_no,
                lexemeKey=keys[exception.lexeme_item_id] if exception.lexeme_item_id is not None else None,
                noteEn=exception.note_en,
                exampleTl=exception.example_tl,
            )
        )
    point = rows.point
    return RuleCard(
        grammar=ItemRef(key=keys[point.item_id], kind="grammar_point", label=Bilingual(tl=point.title_tl, en=point.title_en)),
        level=cast(Level | None, point.level),
        defaultDepth=default_depth,
        explanations=[
            Explanation(
                depth=cast(RuleDepth, row.depth),
                section=cast(ExplanationSection, row.section),
                bodyEnMd=row.body_en_md,
                bodyTlMd=row.body_tl_md,
                bodyEnHtml=row.body_en_html,
                bodyTlHtml=row.body_tl_html,
            )
            for row in sorted(rows.explanations, key=explanation_order)
        ],
        rules=[
            Rule(
                key=keys[rule.item_id],
                type=cast(RuleType, rule.rule_type),
                title=Bilingual(tl=rule.title_tl, en=rule.title_en),
                whyEnMd=rule.why_en_md,
                whyEnHtml=rule.why_en_html,
                steps=steps_of[rule.item_id],
                examples=examples_of[rule.item_id],
                exceptions=exceptions_of[rule.item_id],
            )
            for rule in rows.rules
        ],
    )


def catalogue_router() -> APIRouter:
    router = APIRouter(tags=["catalogue"])

    @router.get(
        "/courses",
        operation_id="listCourses",
        openapi_extra=STUB,
        summary="The courses, and the learner's enrolment in each",
        response_model=CourseList,
        responses=NOT_SIGNED_IN,
    )
    def list_courses(learner: SignedIn) -> CourseList:
        """The courses that have an active pack version, with the learner's enrolment in each, or null where the learner
        is not enrolled. Story E04-002."""
        not_built("E04-002")

    @router.post(
        "/courses/{language}/enrolment",
        operation_id="enrolInCourse",
        openapi_extra=STUB,
        summary="Enrols the learner in a course, or gives the enrolment they have",
        status_code=status.HTTP_201_CREATED,
        response_model=Enrolment,
        responses={
            **ANSWERS,
            200: {"description": "The learner was enrolled already. The enrolment is given unchanged", "model": Enrolment},
        },
    )
    def enrol(language: Language, body: EnrolmentIn, learner: SignedIn) -> Enrolment:
        """Enrols the signed-in learner in the course (study_enrolment), with 201. A second call gives the enrolment
        the learner has, unchanged, with 200. A variety that is not a productive variety of the pack is refused with 422.
        Story E04-002."""
        not_built("E04-002")

    @router.get(
        "/courses/{language}/tree",
        operation_id="getCourseTree",
        summary="The course tree with the learner's progress",
        response_model=CourseTree,
        responses=ANSWERS,
    )
    def get_course_tree(language: Language, learner: SignedIn, db: Db) -> CourseTree:
        """Levels, stages, units and lessons in order, from the active pack version, with the learner's progress on
        each. Stories E04-002 and E14-001."""
        # A node the learner has not started is not_started, and so are the nodes of a course the learner is not
        # enrolled in. A language whose pack has no active version is answered with 404.
        with Session(bind=db) as session:
            course = open_course_or_404(session, language)
            return course_tree(course, study.node_progress(db, learner.learner_id, course.pack.pack_id))

    @router.get(
        "/courses/{language}/up-next",
        operation_id="getUpNext",
        summary="The lesson to do next",
        response_model=UpNext,
        responses=ANSWERS,
    )
    def get_up_next(language: Language, learner: SignedIn, db: Db) -> UpNext:
        """The lesson to do next: an unfinished run first, otherwise the first lesson not completed, in unit order.
        Stories E06-002 and E14-001."""
        # The rule, and what counts as completed, are written in franca.study (progress.py). A learner who is not
        # enrolled in the course has no runs, so the first lesson is up next, as the course tree has every node not
        # started for them. A language whose pack has no active version is answered with 404.
        with Session(bind=db) as session:
            course = open_course_or_404(session, language)
            enrolment = study.enrolment(db, learner.learner_id, course.pack.pack_id)
            progress = study.lesson_progress(db, enrolment.enrolment_id) if enrolment is not None else study.LessonProgress()
            return up_next(course, progress)

    @router.get(
        "/courses/{language}/units/{unitKey}",
        operation_id="getUnitOverview",
        summary="A unit with its lessons and how they connect",
        response_model=UnitOverview,
        responses=ANSWERS,
    )
    def get_unit_overview(language: Language, unitKey: UnitKey, learner: SignedIn, db: Db) -> UnitOverview:  # noqa: N803 - the name in the URL
        """The unit's lessons, with what each lesson teaches, builds on and where it returns. Stories E14-002 and E04-002."""
        # A built-on item is taught in the lesson the lesson file names, or else in the first lesson of the course tree
        # that teaches it. An item that the active pack version does not describe is left out. A key that is not a unit
        # or a domain module of the active version is answered with 404.
        with Session(bind=db) as session:
            course = open_course_or_404(session, language)
            unit = course.node(unitKey, UNIT_TYPES)
            if unit is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The course has no such unit")
            return unit_overview(course, unit, study.node_progress(db, learner.learner_id, course.pack.pack_id))

    @router.get(
        "/courses/{language}/lessons/{lessonKey}",
        operation_id="getLesson",
        summary="A lesson and its activities",
        response_model=Lesson,
        responses=ANSWERS,
    )
    def get_lesson(
        language: Language,
        lessonKey: LessonKey,  # noqa: N803 - the name in the URL
        learner: SignedIn,
        db: Db,
        signer: Annotated[MediaLinks, Depends(media_links)],
        keys: Annotated[RecallKeys, Depends(recall_keys)],
    ) -> Lesson:
        """The lesson's content from the active pack version, step by step, without the accepted answers. The word of
        a recall card, and a word or chunk typed in a gap, is named by an opaque key, and the word is not in the
        lesson's lists of items (decision record 0010). Stories E04-002, E04-006, E04-008 and E15-001."""
        # The right options of a choice, the feedback on them and the help are left out as well. Media files have
        # signed links. No lesson is locked, so a signed-in learner can open any lesson of the course. A key that is not
        # a lesson of the active version is answered with 404.
        with Session(bind=db) as session:
            course = open_course_or_404(session, language)
            node = course.node(lessonKey, ("lesson",))
            if node is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The course has no such lesson")
            return lesson_content(course, node, signer, utc_now(), lambda item_key: keys.key_for(learner.learner_id, lessonKey, item_key))

    @router.get(
        "/courses/{language}/rule-cards/{grammarKey}",
        operation_id="getRuleCard",
        summary="The rule card of a grammar point at its three depths",
        response_model=RuleCard,
        responses=ANSWERS,
    )
    def rule_card(language: Language, grammarKey: ItemKey, learner: SignedIn, db: Db) -> RuleCard:  # noqa: N803 - the name in the URL
        """The grammar point's explanation at the short, full and technical depths, and its rules with their steps,
        examples and exceptions. The explanation and the reason for each rule are sanitised HTML, which the pack
        builder rendered from Markdown and cleaned with nh3 when the pack was built (decision record 0009). The client
        uses the HTML fields. The Markdown fields are deprecated and kept until the API next changes version. Story
        E15-004."""
        # The explanations come in depth order and then in the order of the explanation template, and the rules in key
        # order. defaultDepth is full for a learner who is not enrolled in the course. A key that is not a grammar
        # point of the active version, such as a word or a rule, is answered with 404.
        with Session(bind=db) as session:
            course = open_course_or_404(session, language)
            rows = course.rule_card(grammarKey)
            if rows is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The course has no such grammar point")
            return rule_card_content(rows, study.explanation_depth(db, learner.learner_id, course.pack.pack_id))

    @router.get(
        "/courses/{language}/words/{itemKey}",
        operation_id="getWordCard",
        openapi_extra=STUB,
        summary="The word card: meaning, pronunciation and review state",
        response_model=WordCard,
        responses=ANSWERS,
    )
    def word_card(language: Language, itemKey: ItemKey, learner: SignedIn) -> WordCard:  # noqa: N803 - the name in the URL
        """A word's class, features, pronunciations with recordings, senses and the learner's review state. Story E15-003."""
        not_built("E15-003")

    @router.get(
        "/courses/{language}/interface-text",
        operation_id="getInterfaceText",
        openapi_extra=STUB,
        summary="The pack's names for interface elements, its messages and its glossary",
        response_model=InterfaceText,
        responses=ANSWERS,
    )
    def interface_text(language: Language, learner: SignedIn) -> InterfaceText:
        """Interface text in the course language from the active pack version, with the English name of each element
        for the EN layer. Story E13-011."""
        not_built("E13-011")

    @router.post(
        "/courses/{language}/lookups",
        operation_id="addLookup",
        openapi_extra=STUB,
        summary="Records a looked-up word or sentence, for the next review",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
        responses={**ANSWERS, **REPLAY_CONFLICT},
    )
    def add_lookup(language: Language, body: LookupIn, learner: SignedIn) -> Response:
        """Saves a lookup from an EN mark, a word card or the dictionary (study_lookup). It is put into the next review.
        A lookup sent again by the same learner with the same UUID is saved once. A lookup UUID that belongs to another
        learner is answered with 409 and no content. Story E15-003."""
        not_built("E15-003")

    @router.get(
        "/packs/versions",
        operation_id="listPackVersions",
        openapi_extra=STUB,
        summary="The imported pack versions and their status (owner only)",
        response_model=PackVersionList,
        responses={**NOT_SIGNED_IN, 403: {"description": "Only the owner can see the pack versions"}},
    )
    def pack_versions(learner: OwnerOnly) -> PackVersionList:
        """The pack versions that were imported, newest first, with their status: importing, active, retired or
        failed. Story E03-004."""
        not_built("E03-004")

    return router
