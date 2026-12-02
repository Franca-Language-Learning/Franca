"""The content of the help ladder of a lesson activity (story E07-003, in the three-rung form of story E07-008).

The owner decided on 11 November (whole-app review) that exercises have the same ladder of three rungs:

1. The hint is a tip that names a step of the rule. After a wrong answer whose feedback names a rule step (a checker
   rule of the pack, with its error class, story E07-002), the tip is the question of that step. Otherwise the tip is
   the pack's hint for the gap, and the step it names is the first step on the gap's path through the rule.
2. Stap voor stap has the steps on the gap's path through the activity's rule. A step comes with its question and its
   outcomes, and with the number of the outcome that fits this exercise. The actions of the outcomes are left out,
   because the answer can be read in them.
3. The answer rung has the preferred answer for the learner's variety and the other answers accepted for it. It also
   has the pack's note and the key of the rule.

The rule card is one link away on each rung. Each rung has the key of the activity's grammar point (grammarKey), so
that the client can link to the rule card (getRuleCard). An activity with no grammar point has null there.

A gap has rung 3, and rungs 1 and 2 when its pack fields have them (help_rungs in franca.api.catalogue). Help that the
activity does not have is answered with 404. Nothing is saved here. The device sends the highest rung the learner
opened with the next answer (helpRung in submitAttempt), and the ladder of the result has the next rung.

Before rung 3, no accepted answer or right option is given, and no item key of a word. The grammar key names the rule
and not the word in the gap, and the lesson has it already (decision record 0010). A recall card names its word by an
opaque key in the lesson, and there is no key of the word in its help.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection, select

from franca import catalogue, checking, study
from franca.api.course_types import Bilingual, EnglishFirst, ItemRef
from franca.api.exercises import (
    AnswerHelp,
    ChoiceContent,
    Help,
    HelpStep,
    HintHelp,
    OutcomeChoice,
    RetrievalContent,
    StepsHelp,
    TypedContent,
)
from franca.api.lesson_runs import Marker, english_first, preferred

HINT_RUNG = 1
STEPS_RUNG = 2


def no_help(detail: str) -> HTTPException:
    """The 404 answer for help that the activity does not have."""
    return HTTPException(status.HTTP_404_NOT_FOUND, detail)


@dataclass(frozen=True, slots=True)
class PathStep:
    """A step on a gap's path through the rule: the step's item key and the number of the outcome that fits."""

    key: str
    outcome_no: int


@dataclass(frozen=True, slots=True)
class GapHelp:
    """The help fields of one gap, or of a choice as gap 0, as the pack has them in the activity's payload."""

    slot: int
    rungs: Sequence[int]
    fields: Mapping[str, Any]
    rule_key: str | None

    @property
    def path(self) -> list[PathStep]:
        """The steps on the path through the rule for this gap, in order. A gap of an activity with no rule has none."""
        if self.rule_key is None:
            return []
        return [PathStep(f"{self.rule_key}#{step['step']}", step["outcome"]) for step in self.fields.get("steps", [])]


def failed_step(connection: Connection, run: study.LessonRun, activity_item_id: int, slot: int) -> str | None:
    """The rule step that the feedback of the learner's last answer to the activity names for the gap, when that answer
    was wrong. The step comes from a checker rule of the pack (checking_feedback.step_item_id)."""
    last = study.last_attempts(connection, run.session_id).get(activity_item_id)
    if last is None or last.is_correct is not False:
        return None
    findings = checking.saved_feedback(connection, last.attempt_id)
    return next((finding.step_key for finding in findings if finding.slot == slot and finding.step_key is not None), None)


@dataclass
class HelpLadder:
    """The rungs of the help ladder for the activities of a run's lesson. The marker has the lesson, the learner's
    variety and the accepted answers."""

    marker: Marker

    @property
    def course(self) -> catalogue.Course:
        return self.marker.lesson.course

    def gap(self, activity_id: str, slot: int) -> tuple[GapHelp, catalogue.Activity]:
        """The help fields of the gap. A gap that the activity does not have, or an activity with no answer, such as
        a rule card or a recording, is answered with 404."""
        shown, row = self.marker.lesson.activity(activity_id)
        content = shown.content
        payload: dict[str, Any] = row.payload or {}
        rule_key = payload.get("rule")
        if isinstance(content, ChoiceContent):
            if slot != 0:
                raise no_help("A choice has its help as gap 0")
            return GapHelp(0, content.rungs, payload.get("help", {}), rule_key), row
        if isinstance(content, TypedContent | RetrievalContent):
            rungs = {answer_slot.slot: answer_slot.rungs for answer_slot in content.slots}
            if slot not in rungs:
                raise no_help("The activity has no such gap")
            fields: Mapping[str, Any] = next((gap for gap in payload.get("answers", []) if gap.get("slot", 0) == slot), {})
            return GapHelp(slot, rungs[slot], fields, rule_key), row
        raise no_help("The activity has no help ladder")

    def rung(self, activity_id: str, rung: int, slot: int, failed: str | None) -> Help:
        """The content of one rung for one gap. failed is the rule step that the last wrong answer went wrong at, or
        None. A rung that the gap does not have is answered with 404."""
        gap, row = self.gap(activity_id, slot)
        if rung not in gap.rungs:
            raise no_help("The gap has no such rung")
        grammar_key = self.grammar_key(row)
        if rung == HINT_RUNG:
            return Help(slot=gap.slot, rung=rung, content=self.hint(gap, failed, grammar_key))
        if rung == STEPS_RUNG:
            return Help(slot=gap.slot, rung=rung, content=self.steps(gap, grammar_key))
        return Help(slot=gap.slot, rung=rung, content=self.answer(gap, row, grammar_key))

    def grammar_key(self, row: catalogue.Activity) -> str | None:
        """The key of the activity's grammar point, which opens its rule card, or None when it has none."""
        if row.grammar_item_id is None:
            return None
        return self.course.keys([row.grammar_item_id]).get(row.grammar_item_id)

    def hint(self, gap: GapHelp, failed: str | None, grammar_key: str | None) -> HintHelp:
        """The tip that names the step that went wrong, or the pack's hint with the first step on the path."""
        if failed is not None:
            question = self.questions([failed]).get(failed)
            if question is not None:
                return HintHelp(kind="hint", text=question, stepKey=failed, grammarKey=grammar_key)
        path = gap.path
        text = english_first(gap.fields.get("hint"))
        if text is None:
            # help_rungs gives rung 1 to a gap that has a hint, so this line is reached when the two disagree.
            raise no_help("The gap has no such rung")
        return HintHelp(kind="hint", text=text, stepKey=path[0].key if path else None, grammarKey=grammar_key)

    def questions(self, step_keys: Sequence[str]) -> dict[str, EnglishFirst]:
        """The question of each rule step of the run's pack version, by step key. A key that is not a step is left out."""
        ids = {item_id: key for key in step_keys if (item_id := self.course.item_id(key)) is not None}
        rows = self.course.session.execute(
            select(catalogue.RuleStep.item_id, catalogue.RuleStep.question_en, catalogue.RuleStep.question_tl).where(
                catalogue.RuleStep.pack_version_id == self.course.pack_version_id, catalogue.RuleStep.item_id.in_(ids)
            )
        )
        return {ids[item_id]: EnglishFirst(en=en, tl=tl) for item_id, en, tl in rows}

    def steps(self, gap: GapHelp, grammar_key: str | None) -> StepsHelp:
        """The steps on the gap's path through the rule, with the outcomes of each and the one that fits."""
        rule_id = self.course.item_id(gap.rule_key) if gap.rule_key is not None else None
        label = self.course.labels([rule_id]).get(rule_id) if rule_id is not None else None
        if gap.rule_key is None or label is None:
            # help_rungs gives rung 2 to a gap with a path. A path whose rule is not in the pack version has no steps.
            raise no_help("The gap has no such rung")
        path = gap.path
        questions = self.questions([step.key for step in path])
        outcomes = self.outcomes([step.key for step in path])
        return StepsHelp(
            kind="steps",
            rule=ItemRef(key=gap.rule_key, kind="rule", label=Bilingual(tl=label.tl, en=label.en)),
            steps=[
                HelpStep(key=step.key, question=questions[step.key], outcomes=outcomes.get(step.key, []), expectedOutcomeNo=step.outcome_no)
                for step in path
                if step.key in questions
            ],
            grammarKey=grammar_key,
        )

    def outcomes(self, step_keys: Sequence[str]) -> dict[str, list[OutcomeChoice]]:
        """The outcomes of each rule step, in their order, by step key, without the actions."""
        ids = {item_id: key for key in step_keys if (item_id := self.course.item_id(key)) is not None}
        rows = self.course.session.execute(
            select(
                catalogue.RuleStepOutcome.step_item_id,
                catalogue.RuleStepOutcome.outcome_no,
                catalogue.RuleStepOutcome.answer_en,
                catalogue.RuleStepOutcome.answer_tl,
            )
            .where(
                catalogue.RuleStepOutcome.pack_version_id == self.course.pack_version_id,
                catalogue.RuleStepOutcome.step_item_id.in_(ids),
            )
            .order_by(catalogue.RuleStepOutcome.step_item_id, catalogue.RuleStepOutcome.outcome_no)
        )
        found: dict[str, list[OutcomeChoice]] = {}
        for step_id, outcome_no, en, tl in rows:
            found.setdefault(ids[step_id], []).append(OutcomeChoice(no=outcome_no, answer=EnglishFirst(en=en, tl=tl)))
        return found

    def answer(self, gap: GapHelp, row: catalogue.Activity, grammar_key: str | None) -> AnswerHelp:
        """The answer with the keys of the rule card. For a choice, the answer is the text of the right option, or
        the texts of the right options on lines of their own."""
        payload: dict[str, Any] = row.payload or {}
        if "options" in payload:
            right = [option.get("tl") or option.get("en") or "" for option in payload["options"] if option.get("correct")]
            text, also = "\n".join(right), []
        else:
            variety = self.marker.variety_code
            options = self.marker.accepted_answers(row).get(gap.slot, [])
            text = preferred(options, variety) or (options[0].text if options else "")
            also = [option.text for option in options if option.variety in (None, variety) and option.text != text]
        return AnswerHelp(
            kind="answer",
            answer=text,
            alsoAccepted=also,
            note=english_first(gap.fields.get("note")),
            grammarKey=grammar_key,
            ruleKey=gap.rule_key,
        )
