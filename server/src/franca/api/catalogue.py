"""Routes for the course content (M1 contract, decision record 0004): the learner's courses, the course tree and Up
next, the unit overview, the lesson, the rule card, the word card, the pack's interface text, word lookups and the
owner's list of pack versions.

The routes are in the contract before they are built. Each one answers 501 until the story named in its docstring
is done.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, ConfigDict, Field
from pydantic.config import JsonDict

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
from franca.api.dependencies import NOT_SIGNED_IN, OwnerOnly, SignedIn
from franca.api.exercises import ChoiceContent, RetrievalContent, TypedContent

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
    items: list[str] = Field(description="The keys of the items the activity uses")
    productionTargets: list[str] = Field(description="The keys of the items the learner has to produce")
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
                    "teaches": [examples.GRAMMAR_POINT, examples.WORD],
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
                                    "items": ["fx:grammar:niet-geen", "fx:lexeme:zakje"],
                                    "productionTargets": ["fx:grammar:niet-geen"],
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
                                    "items": ["fx:lexeme:zakje"],
                                    "productionTargets": ["fx:lexeme:zakje"],
                                    "content": {
                                        "kind": "retrieval",
                                        "itemKey": "fx:lexeme:zakje",
                                        "direction": "recall",
                                        "cue": {"tl": None, "en": "Fixture gloss"},
                                        "picture": examples.PICTURE,
                                        "audio": examples.AUDIO,
                                        "slots": [{"slot": 0, "rungs": [1, 3]}],
                                    },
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
    teaches: list[ItemRef]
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
        description="Start and end, in Unicode code points of tl, of the part the rule is about, for the grammar-focus underline"
    )


class RuleException(BaseModel):
    no: int
    lexemeKey: str | None
    noteEn: str
    exampleTl: str | None


class Rule(BaseModel):
    key: str
    type: Literal["decision", "formation", "spelling", "sound_spelling"]
    title: Bilingual
    whyEnMd: str | None = Field(deprecated=True, description=markdown_source("whyEnHtml"))
    whyEnHtml: str | None = Field(description="Why the rule is as it is. " + RULE_CARD_HTML)
    steps: list[RuleStep]
    examples: list[RuleExample]
    exceptions: list[RuleException]


class Explanation(BaseModel):
    depth: Literal["short", "full", "technical"]
    section: Literal["concept", "elements", "how_it_works", "variations", "exceptions", "common_errors", "contrast_and_varieties"]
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
        openapi_extra=STUB,
        summary="The course tree with the learner's progress",
        response_model=CourseTree,
        responses=ANSWERS,
    )
    def course_tree(language: Language, learner: SignedIn) -> CourseTree:
        """Levels, stages, units and lessons in order, from the active pack version, with the learner's progress on
        each. Stories E04-002 and E14-001."""
        not_built("E04-002")

    @router.get(
        "/courses/{language}/up-next",
        operation_id="getUpNext",
        openapi_extra=STUB,
        summary="The lesson to do next",
        response_model=UpNext,
        responses=ANSWERS,
    )
    def up_next(language: Language, learner: SignedIn) -> UpNext:
        """The lesson to do next: an unfinished run first, otherwise the first lesson not completed, in unit order.
        Stories E06-002 and E14-001."""
        not_built("E06-002")

    @router.get(
        "/courses/{language}/units/{unitKey}",
        operation_id="getUnitOverview",
        openapi_extra=STUB,
        summary="A unit with its lessons and how they connect",
        response_model=UnitOverview,
        responses=ANSWERS,
    )
    def unit_overview(language: Language, unitKey: UnitKey, learner: SignedIn) -> UnitOverview:  # noqa: N803 - the name in the URL
        """The unit's lessons, with what each lesson teaches, builds on and where it returns. Stories E14-002 and E04-002."""
        not_built("E14-002")

    @router.get(
        "/courses/{language}/lessons/{lessonKey}",
        operation_id="getLesson",
        openapi_extra=STUB,
        summary="A lesson and its activities",
        response_model=Lesson,
        responses=ANSWERS,
    )
    def lesson(language: Language, lessonKey: LessonKey, learner: SignedIn) -> Lesson:  # noqa: N803 - the name in the URL
        """The lesson's content from the active pack version, step by step, without the accepted answers. Stories
        E04-002 and E15-001."""
        not_built("E04-002")

    @router.get(
        "/courses/{language}/rule-cards/{grammarKey}",
        operation_id="getRuleCard",
        openapi_extra=STUB,
        summary="The rule card of a grammar point at its three depths",
        response_model=RuleCard,
        responses=ANSWERS,
    )
    def rule_card(language: Language, grammarKey: ItemKey, learner: SignedIn) -> RuleCard:  # noqa: N803 - the name in the URL
        """The grammar point's explanation at the short, full and technical depths, and its rules with their steps,
        examples and exceptions. The explanation and the reason for each rule are sanitised HTML, which the pack
        builder rendered from Markdown and cleaned with nh3 when the pack was built (decision record 0009). The client
        uses the HTML fields. The Markdown fields are deprecated and kept until the API next changes version. Story
        E15-004."""
        not_built("E15-004")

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
