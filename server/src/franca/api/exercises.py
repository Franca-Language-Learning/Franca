"""The shapes of an exercise, its answer, its result and its help ladder, shared by lessons and reviews (M1 contract,
decision record 0004).

The design has the same help in every exercise, reviews included: a tip that names a step of the rule, step by step,
and the answer (story E07-008). A grammar card is reviewed as a sentence with a gap, in the same shape as the lesson
exercise it comes from.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from franca.api import examples
from franca.api.course_types import ITEM_KEY_PATTERN, EnglishFirst, Feedback, ItemRef, MediaRef, Prompt, Timestamp, Verdict

# A rule step's item key: <rule key>#<step id>.
STEP_KEY_PATTERN = ITEM_KEY_PATTERN.removesuffix("$") + r"#[a-z0-9]+(-[a-z0-9]+)*$"
# The lesson schema allows up to 20 gaps or options in an exercise.
Slot = Annotated[int, Field(ge=0, le=19, description="The gap, from 0")]
OptionNo = Annotated[int, Field(ge=0, le=19)]
Rung = Literal[1, 2, 3]
InputMode = Literal["typed", "tapped", "spoken", "handwritten"]

# --- the exercise


class Segment(BaseModel):
    """A piece of a typed exercise: text, or a gap for the learner's answer."""

    text: str | None = Field(description="Text to show, or null for a gap")
    slot: int | None = Field(description="The number of the gap, from 0, or null for text")


class AnswerSlot(BaseModel):
    slot: int
    rungs: list[Rung] = Field(
        description="The help ladder rungs this gap has (story E07-008): 1 hint, 2 step by step, 3 answer. Rung 3 is in the list for every gap"
    )


class TypedContent(BaseModel):
    """An answer typed into one or more gaps, such as a cloze, a translation or sentence building."""

    kind: Literal["typed"]
    segments: list[Segment]
    en: str | None = Field(description="The English of the whole sentence, for its EN mark, or null when the pack has none")
    slots: list[AnswerSlot]


class ChoiceOption(BaseModel):
    no: int = Field(description="The option's number, from 0, sent back in the answer")
    text: Prompt


class ChoiceContent(BaseModel):
    """Choice, true or false, and structured input."""

    kind: Literal["choice"]
    options: list[ChoiceOption]
    multiple: bool = Field(description="Whether more than one option can be chosen")
    rungs: list[Rung] = Field(description="The help ladder rungs of the choice, asked for as gap 0. Rung 3 is in the list")


class RetrievalContent(BaseModel):
    """A retrieval card for a word: the learner recalls the word, types it, then sees it. On a recall card the word is
    not named before the learner answers (decision record 0010). The word and its recording are in the result of the
    answer, in expected and expectedAudio."""

    kind: Literal["retrieval"]
    itemKey: str = Field(
        description="For a recognition card, the item key of the word. For a recall card, an opaque key in its place, of the form "
        "<language>:recall:<26 letters and digits>, which stays the same when the learner opens the lesson again. A recognition card "
        "for a word hidden on another card of the same lesson, such as the word of a recall card or a word typed in a gap, has the "
        "opaque key too. No item has an opaque key as its item key"
    )
    direction: Literal["recall", "recognise"]
    cue: Prompt
    picture: MediaRef | None = Field(description="On a recall card, the description of the picture is in English alone (alt.tl is null)")
    audio: MediaRef | None = Field(
        description="The recording of the word, played after the answer. Null on a recall card. There the recording is in "
        "expectedAudio of the result of the answer"
    )
    slots: list[AnswerSlot]


# The exercises that have an answer. A review card has one of these.
ExerciseContent = Annotated[TypedContent | ChoiceContent | RetrievalContent, Field(discriminator="kind")]

# --- the answer


class SlotAnswer(BaseModel):
    slot: Slot
    text: str = Field(max_length=1000, description="What the learner typed, as typed")


class StepAnswer(BaseModel):
    stepKey: str = Field(pattern=STEP_KEY_PATTERN, max_length=200, description="The rule step, <rule key>#<step id>")
    outcomeNo: int = Field(ge=1, le=20, description="The outcome the learner chose")


class AnswerFields(BaseModel):
    """The fields of an answer to an exercise, in a lesson or a review."""

    answers: list[SlotAnswer] = Field(default_factory=list, max_length=20, description="Typed answers, one for each gap")
    choices: list[OptionNo] = Field(default_factory=list, max_length=20, description="The numbers of the options chosen, for a choice")
    inputMode: InputMode
    helpRung: int = Field(
        ge=0,
        le=3,
        description="The highest rung of the help ladder the learner opened, on any gap, before this answer. The device sends it, "
        "because getHelp records nothing. Each card of the answer is graded by this rung, and in a lesson run by the higher of this "
        "rung and the highest rung of the earlier answers to the activity in the run (submitAttempt). A right answer after step by "
        "step is Hard",
    )
    steps: list[StepAnswer] = Field(default_factory=list, max_length=20, description="The answers given in step by step, in order")
    startedAt: Timestamp
    answeredAt: Timestamp


# --- the result


class SlotResult(BaseModel):
    slot: int
    verdict: Verdict
    expected: str | None = Field(description="The preferred answer. Given when the answer is right, or after the answer rung")
    expectedAudio: MediaRef | None = Field(
        description="The recording of the preferred answer of a recall card, given with expected when the pack has one. Null for other "
        "exercises (decision record 0010)"
    )


class ChoiceResult(BaseModel):
    no: int
    correct: bool = Field(description="Whether the option is one of the right ones")
    chosen: bool
    feedback: EnglishFirst | None


class StepResult(BaseModel):
    stepKey: str
    correct: bool


class Ladder(BaseModel):
    """The state of the help ladder after the answer (story E07-008)."""

    rung: int = Field(ge=0, le=3, description="The highest rung shown: 0 none, 1 hint, 2 step by step, 3 answer")
    next: int | None = Field(
        description="The rung the learner can open next, or null when the answer is right or the answer rung was shown"
    )


class ResultFields(BaseModel):
    """The check of an answer, in a lesson or a review."""

    attemptUuid: str
    verdict: Verdict = Field(description="For the whole answer: correct when every gap is correct or almost")
    slots: list[SlotResult]
    choices: list[ChoiceResult]
    steps: list[StepResult] = Field(description="Which step by step answers were right. The first wrong one is named in the feedback")
    feedback: list[Feedback]
    ladder: Ladder


# --- the help ladder


# The description of grammarKey on the hint and on step by step. The field was added to both after the contract freeze
# (story E07-003).
RULE_CARD_LINK = "The grammar point of the exercise, whose rule card the client can link to (getRuleCard), or null when there is none"


class HintHelp(BaseModel):
    """The first rung: a tip that names the step of the rule to think about."""

    kind: Literal["hint"]
    text: EnglishFirst
    stepKey: str | None = Field(
        description=(
            "The rule step the tip is about. After a wrong answer whose feedback names a rule step, this is that step, and"
            " otherwise it is the first step on the gap's path. It is null when there is no such step"
        )
    )
    grammarKey: str | None = Field(default=None, description=RULE_CARD_LINK)


class OutcomeChoice(BaseModel):
    no: int
    answer: EnglishFirst


class HelpStep(BaseModel):
    key: str
    question: EnglishFirst
    outcomes: list[OutcomeChoice]
    expectedOutcomeNo: int = Field(
        description="The outcome that fits this exercise, so that the client can say at once whether the choice is right"
    )


class StepsHelp(BaseModel):
    kind: Literal["steps"]
    rule: ItemRef
    steps: list[HelpStep] = Field(description="The steps on the path through the rule for this exercise, in order")
    grammarKey: str | None = Field(default=None, description=RULE_CARD_LINK)


class AnswerHelp(BaseModel):
    kind: Literal["answer"]
    answer: str = Field(description="The preferred answer for the learner's variety")
    alsoAccepted: list[str]
    note: EnglishFirst | None = Field(description="Why this is the answer, when the pack says")
    grammarKey: str | None = Field(description="The grammar point whose rule card the answer links to")
    ruleKey: str | None


HelpContent = Annotated[HintHelp | StepsHelp | AnswerHelp, Field(discriminator="kind")]


class Help(BaseModel):
    """One rung of the help ladder for one gap, in a lesson activity or a review card."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "slot": 0,
                    "rung": 1,
                    "content": {
                        "kind": "hint",
                        "text": {"en": "Fixture hint.", "tl": None},
                        "stepKey": examples.STEP_KEY,
                        "grammarKey": "fx:grammar:niet-geen",
                    },
                },
                {
                    "slot": 0,
                    "rung": 3,
                    "content": {
                        "kind": "answer",
                        "answer": "fixture answer",
                        "alsoAccepted": [],
                        "note": {"en": "Fixture note on the answer.", "tl": None},
                        "grammarKey": "fx:grammar:niet-geen",
                        "ruleKey": examples.RULE_KEY,
                    },
                },
            ]
        }
    )

    slot: int
    rung: int = Field(ge=1, le=3)
    content: HelpContent
