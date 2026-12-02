"""Helpers of the lesson run routes (story E06-001) for a run's lesson: finding an activity and marking an answer, and
the review cards that are scheduled after an answer.

The lesson of a run is read at the pack version the run was started with (RunLesson). The activities are taken from
the same lesson content that getLesson gives, so an item hidden on a card of the lesson has its opaque key in the
result of an answer, as in the lesson (decision record 0010). The opaque key is mapped back to its item with
RecallKeys, and a key that maps to no production target of the activity is answered with 404.

Answers are marked by the AnswerChecker in app.state, which is check_answer from franca.checking (story E07-001), the
one the pack builder uses for its answer tests. It gives a verdict for each gap. The checker is given the learner's
typo and accent setting (identity_preferences.typo_tolerance, read with franca.identity) and the other forms of the
words and chunks that the activity uses (Course.other_forms in franca.catalogue), so that a typo that makes another
form is wrong (story E06-012). The other forms include the other article of each noun (story E03-009).

The checker is also given a GapContext, so that it names the errors of a wrong or almost answer (story E07-002): the
parser of the pack's language (app.state.answer_parsers, franca.checking.parser_for), the checker rules of the grammar
points that the activity practises (app.state.checker_rules, by pack version), and the text before and after the gap,
with the other gaps filled in with their preferred answers, and the definite articles of a gender in the pack
(Course.gender_articles, story E03-009), so that the article of another gender is named gender. The errors are the feedback of the result, and they are
saved as rows of checking_feedback. The word of the accepted answer is given as a suggestion only when the gap's
answer is shown (SlotResult.expected), so that the feedback does not give the answer away before the answer rung. An
answer that matched an accepted answer of another variety than the learner's has a note in the feedback that names the
variety (layer accepted_answer, no error type), after the errors of the gap.

The grade of each card is inferred by franca.memory (story E05-003) and the card is scheduled by franca.memory (story
E05-002), which writes the row of memory_review_log when the schedule is changed. For an answer that is sent again, the
result is worked out again from what was saved, so that it is the same result, even when the learner has changed their
typo and accent setting since. The setting an answer was marked with is saved with it (study_attempt.typo_tolerance,
story E06-013). The verdict of the answer is study_attempt.is_correct. The gaps are marked again from the saved
response with the saved setting (Marker.mark_again), and the feedback is read from checking_feedback. The grade and due
time of the cards are taken from the review log as it was when the answer was given. In the state of a run, the verdict
of the last answer to an activity is study_attempt.is_correct (saved_verdict).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property
from typing import Any, Literal, cast

from fastapi import HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from franca import catalogue, checking, identity, memory, study
from franca.api.catalogue import Activity, Lesson, LessonReader, lesson_content, speaker_of
from franca.api.course_types import EnglishFirst, ErrorType, Feedback, MediaRef, ScheduledCard, Verdict
from franca.api.exercises import (
    ChoiceContent,
    ChoiceResult,
    Ladder,
    OptionNo,
    RetrievalContent,
    SlotAnswer,
    SlotResult,
    StepAnswer,
    StepResult,
    TypedContent,
)
from franca.api.media_links import MediaLinks
from franca.api.recall_keys import RecallKeys
from franca.platform import iso

ANSWER_RUNG = 3


@dataclass(frozen=True, slots=True)
class CheckingTools:
    """What answers are checked with: the answer checker, the parser for each pack language and the checker rules of
    each pack version, as create_app puts them in app.state."""

    checker: catalogue.AnswerChecker
    parser_for: checking.ParserFor
    rules_for: checking.RulesFor


def checking_tools(request: Request) -> CheckingTools:
    """The checking tools that create_app puts in app.state."""
    state = request.app.state
    return CheckingTools(state.answer_checker, state.answer_parsers, state.checker_rules)


def refuse(detail: str) -> HTTPException:
    """A request whose answer cannot be saved, with the reason in detail."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


class SavedResponse(BaseModel):
    """The learner's answer as it is kept in study_attempt.response, in JSON, so that an answer sent again can be
    compared with the saved one and marked again."""

    answers: list[SlotAnswer] = Field(default_factory=list)
    choices: list[OptionNo] = Field(default_factory=list)
    steps: list[StepAnswer] = Field(default_factory=list)


def saved_verdict(is_correct: bool | None) -> Verdict:
    """The verdict of an answer that was saved before, from study_attempt.is_correct (the reverse of Marked.is_correct)."""
    if is_correct is None:
        return "not_checked"
    return "correct" if is_correct else "wrong"


@dataclass(frozen=True, slots=True)
class CardTarget:
    """A production target of an activity, with the key it is shown by in the lesson and the card that is scheduled
    for an answer."""

    item_id: int
    shown_key: str
    card: memory.CardKey


@dataclass(frozen=True, slots=True)
class Marked:
    """The marks of an answer: a verdict for the answer, a result for each part of it that was answered, and the
    remarks on the gaps."""

    verdict: Verdict
    slots: list[SlotResult]
    choices: list[ChoiceResult]
    steps: list[StepResult]
    ladder: Ladder
    help_steps: tuple[study.HelpStep, ...]
    feedback: list[checking.Finding]

    @property
    def is_correct(self) -> bool | None:
        """study_attempt.is_correct: None for an activity that is not checked automatically."""
        return None if self.verdict == "not_checked" else self.verdict == "correct"


@dataclass
class RunLesson:
    """The lesson of a run at the run's pack version: the content the learner sees, and the activity rows of the pack."""

    course: catalogue.Course
    key: str
    content: Lesson
    shown: dict[str, Activity]
    rows: dict[str, catalogue.Activity]

    @property
    def order(self) -> list[str]:
        """The activity ids in the order the player shows them."""
        return list(self.shown)

    def activity(self, activity_id: str) -> tuple[Activity, catalogue.Activity]:
        """The activity as the learner sees it and as the pack has it. An id that is not an activity of the lesson is
        answered with 404."""
        if activity_id not in self.shown:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "The lesson has no such activity")
        return self.shown[activity_id], self.rows[activity_id]


def open_run_lesson(session: Session, run: study.LessonRun, signer: MediaLinks, keys: RecallKeys, now: datetime) -> RunLesson:
    """The lesson of the run at its pack version. A version that is no longer there is answered with 404."""
    found = session.execute(
        select(catalogue.Pack, catalogue.PackVersion)
        .join(catalogue.PackVersion, catalogue.PackVersion.pack_id == catalogue.Pack.pack_id)
        .where(catalogue.Pack.pack_id == run.pack_id, catalogue.PackVersion.version == run.pack_version)
    ).first()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The pack version of the run is no longer there")
    course = catalogue.Course(session, found[0], found[1])
    node = course.nodes_by_id([run.lesson_item_id]).get(run.lesson_item_id)
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The pack version of the run has no such lesson")
    lesson_key = course.keys([node.item_id])[node.item_id]
    content = lesson_content(course, node, signer, now, lambda item_key: keys.key_for(run.learner_id, lesson_key, item_key))
    shown = {activity.id: activity for step in content.steps for activity in step.activities}
    rows = course.activities(node.item_id)
    row_keys = course.keys(row.item_id for row in rows)
    by_id = {row_keys[row.item_id].partition("#")[2]: row for row in rows}
    return RunLesson(course, lesson_key, content, shown, {activity_id: by_id[activity_id] for activity_id in shown})


def card_targets(lesson: RunLesson, activity_id: str, learner_id: int, keys: RecallKeys) -> list[CardTarget]:
    """The production targets of the activity that have review cards, in the order of the keys they are shown by. The
    card of a retrieval card has the card's direction. Any other production target is practised in the recall
    direction when its kind has one, such as a word typed in a gap or a grammar point."""
    shown, row = lesson.activity(activity_id)
    targets = [use.item_id for use in lesson.course.activity_uses([row.item_id]) if use.production_target]
    real = {key: item_id for item_id, key in lesson.course.keys(targets).items()}
    rows = lesson.course.session.execute(select(catalogue.Item.item_id, catalogue.Item.kind).where(catalogue.Item.item_id.in_(targets)))
    kinds = {item_id: kind for item_id, kind in rows}
    found = []
    for shown_key in shown.productionTargets:
        item_key = shown_key if shown_key in real else keys.item_for(learner_id, lesson.key, shown_key, real)
        if item_key is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "The lesson has no such item")
        item_id = real[item_key]
        direction = card_direction(shown.content, shown_key, kinds[item_id])
        if direction is not None:
            found.append(CardTarget(item_id, shown_key, memory.CardKey(direction)))
    return found


def card_direction(content: object, shown_key: str, kind: str) -> memory.Direction | None:
    if isinstance(content, RetrievalContent) and content.itemKey == shown_key:
        return content.direction
    directions = memory.FIRST_DIRECTIONS.get(kind, ())
    if "recall" in directions:
        return "recall"
    return directions[0] if directions else None


@dataclass
class Marker:
    """Marks the answers to the activities of a run's lesson, with the learner's variety and typo and accent setting."""

    lesson: RunLesson
    variety_id: int
    tolerance: checking.Tolerance
    tools: CheckingTools
    signer: MediaLinks
    now: datetime

    @classmethod
    def for_run(
        cls,
        connection: Connection,
        lesson: RunLesson,
        run: study.LessonRun,
        tools: CheckingTools,
        signer: MediaLinks,
        now: datetime,
    ) -> Marker:
        """The marker for the answers of the run's learner."""
        return cls(lesson, run.variety_id, identity.typo_tolerance(connection, run.learner_id), tools, signer, now)

    def mark_again(self, activity_id: str, saved: study.SavedAttempt, targets: list[CardTarget]) -> Marked:
        """The marks of an answer that was saved before, with the verdict it was saved with (study_attempt.is_correct).

        The answer is marked with the setting it was saved with (study_attempt.typo_tolerance, story E06-013), so the
        gaps get the verdicts they had, whatever the learner's setting is now.

        An answer saved before migration 0008 has no setting, and it is marked with the learner's setting. When the
        saved setting or the learner's setting gives another verdict, the answer is marked with lenient if it was saved
        as right, or with strict if it was saved as wrong. With no saved setting, this happens when the learner has
        changed the setting since. With a saved setting, it can happen when the checker has changed since. Each setting
        accepts the answers that a stricter setting accepts, so this gives the saved verdict, and the gaps get the
        verdicts they had when the answer was right or has one gap. For a wrong answer with several gaps, a gap that
        was almost can be wrong now, or the other way round."""
        response = SavedResponse.model_validate_json(saved.given.response)
        first = self if saved.typo_tolerance is None else replace(self, tolerance=saved.typo_tolerance)
        marked = first.mark(activity_id, response, saved.given.help_rung, targets)
        if marked.is_correct == saved.is_correct:
            return marked
        tolerance: checking.Tolerance = "lenient" if saved.is_correct else "strict"
        return replace(self, tolerance=tolerance).mark(activity_id, response, saved.given.help_rung, targets)

    def mark(self, activity_id: str, response: SavedResponse, help_rung: int, targets: list[CardTarget]) -> Marked:
        """The marks of an answer. An answer that does not fit the activity, such as a gap the activity does not have
        or an answer to a rule card, is answered with 422."""
        shown, row = self.lesson.activity(activity_id)
        content = shown.content
        payload: dict[str, Any] = row.payload or {}
        if not isinstance(content, TypedContent | ChoiceContent | RetrievalContent):
            raise refuse("activity-takes-no-answer")
        steps, help_steps = self.mark_steps(payload, response.steps)
        activity_type = self.lesson.course.session.get(catalogue.ActivityType, row.activity_type)
        checked = activity_type is not None and activity_type.auto_graded
        feedback: list[checking.Finding] = []
        if isinstance(content, ChoiceContent):
            verdict, choices = self.mark_choice(payload, response.choices, checked)
            slots: list[SlotResult] = []
            rungs = list(content.rungs)
        else:
            verdict, slots, feedback = self.mark_gaps(row, content, response.answers, help_rung, checked, targets)
            choices = []
            rungs = sorted({rung for slot in content.slots for rung in slot.rungs})
        finished = verdict in ("correct", "not_checked") or help_rung >= ANSWER_RUNG
        if not finished:
            # Until the answer is right or comes after the answer rung, the options that were not chosen are left out,
            # so that the right option is not given while there is more help on the ladder (as for SlotResult.expected).
            choices = [choice for choice in choices if choice.chosen]
        ladder = Ladder(rung=help_rung, next=None if finished else min(rung for rung in [*rungs, ANSWER_RUNG] if rung > help_rung))
        return Marked(verdict, slots, choices, steps, ladder, help_steps, feedback)

    def mark_gaps(
        self,
        row: catalogue.Activity,
        content: TypedContent | RetrievalContent,
        answers: list[SlotAnswer],
        help_rung: int,
        checked: bool,
        targets: list[CardTarget],
    ) -> tuple[Verdict, list[SlotResult], list[checking.Finding]]:
        gaps = [slot.slot for slot in content.slots]
        given = {answer.slot: answer.text for answer in answers}
        if len(given) != len(answers):
            raise refuse("gap-answered-twice")
        if not set(given) <= set(gaps):
            raise refuse("no-such-gap")
        if not checked:
            return "not_checked", [SlotResult(slot=gap, verdict="not_checked", expected=None, expectedAudio=None) for gap in gaps], []
        accepted = self.accepted_answers(row)
        forms = self.lesson.course.other_forms(row.item_id)
        segments: list[dict[str, Any]] = (row.payload or {}).get("segments", [])
        fill = {gap: text for gap, options in accepted.items() if (text := preferred(options, self.variety_code)) is not None}
        results, feedback = [], []
        for gap in gaps:
            options = accepted.get(gap, [])
            text = given.get(gap, "")
            verdict: Verdict = "wrong"
            found = checking.Verdict("wrong")
            if text.strip() and options:
                before, after = checking.text_around(segments, gap, fill)
                context = replace(self.context, rules=self.activity_rules(row), before=before, after=after)
                found = self.tools.checker(text, options, self.variety_code, other_forms=forms, tolerance=self.tolerance, context=context)
                verdict = found.verdict
            show = verdict != "wrong" or help_rung >= ANSWER_RUNG
            expected = preferred(options, self.variety_code) if show else None
            audio = self.recording(content, targets) if expected is not None else None
            results.append(SlotResult(slot=gap, verdict=verdict, expected=expected, expectedAudio=audio))
            feedback += [replace(finding, slot=gap, suggestion=finding.suggestion if show else None) for finding in found.findings]
            if found.variety is not None and found.variety in self.variety_names:
                feedback.append(checking.other_variety_note(gap, self.variety_names[found.variety]))
        right = all(result.verdict in ("correct", "almost") for result in results)
        return ("correct" if right else "wrong"), results, feedback

    @cached_property
    def context(self) -> checking.GapContext:
        """The context of each gap, with the parser of the pack's language and the definite articles of a gender in
        the run's pack version (story E03-009)."""
        course = self.lesson.course
        return checking.GapContext(parse=self.tools.parser_for(course.pack.language), gender_articles=course.gender_articles())

    @cached_property
    def pack_rules(self) -> Mapping[str, Sequence[checking.CheckerRule]]:
        """The checker rules of the run's pack version, by grammar point key."""
        course = self.lesson.course
        return self.tools.rules_for(course.pack.language, course.version.version)

    def activity_rules(self, row: catalogue.Activity) -> tuple[checking.CheckerRule, ...]:
        """The checker rules of the activity's grammar point and of the grammar points among its items, in that order."""
        course = self.lesson.course
        ids = [row.grammar_item_id] if row.grammar_item_id is not None else []
        ids += [use.item_id for use in course.activity_uses([row.item_id])]
        keys = course.keys(ids)
        grammar = dict.fromkeys(keys[item_id] for item_id in ids if item_id in keys)
        return tuple(rule for key in grammar for rule in self.pack_rules.get(key, ()))

    def mark_choice(self, payload: Mapping[str, Any], chosen: list[int], checked: bool) -> tuple[Verdict, list[ChoiceResult]]:
        options: list[dict[str, Any]] = payload.get("options", [])
        if len(set(chosen)) != len(chosen):
            raise refuse("option-chosen-twice")
        if any(no >= len(options) for no in chosen):
            raise refuse("no-such-option")
        right = {no for no, option in enumerate(options) if option.get("correct")}
        results = [
            ChoiceResult(no=no, correct=no in right, chosen=no in chosen, feedback=english_first(option.get("feedback")))
            for no, option in enumerate(options)
        ]
        if not checked:
            return "not_checked", results
        return ("correct" if right and set(chosen) == right else "wrong"), results

    def mark_steps(self, payload: Mapping[str, Any], answers: list[StepAnswer]) -> tuple[list[StepResult], tuple[study.HelpStep, ...]]:
        """The answers given in step by step, each right when it is the outcome on the path through the rule for this
        exercise. A step key that is not an item of the pack is answered with 422."""
        rule = payload.get("rule")
        helps = [*payload.get("answers", []), payload.get("help", {})]
        path = {(f"{rule}#{step['step']}", step["outcome"]) for help_fields in helps for step in help_fields.get("steps", [])}
        results, saved = [], []
        for answer in answers:
            step_id = self.lesson.course.item_id(answer.stepKey)
            if step_id is None:
                raise refuse("no-such-step")
            correct = (answer.stepKey, answer.outcomeNo) in path
            results.append(StepResult(stepKey=answer.stepKey, correct=correct))
            saved.append(study.HelpStep(step_id, correct))
        return results, tuple(saved)

    def accepted_answers(self, row: catalogue.Activity) -> dict[int, list[catalogue.Accepted]]:
        rows = self.lesson.course.session.scalars(
            select(catalogue.AcceptedAnswer)
            .where(
                catalogue.AcceptedAnswer.pack_version_id == row.pack_version_id, catalogue.AcceptedAnswer.activity_item_id == row.item_id
            )
            .order_by(catalogue.AcceptedAnswer.slot, catalogue.AcceptedAnswer.preferred.desc(), catalogue.AcceptedAnswer.answer_no)
        )
        codes = self.variety_codes
        found: dict[int, list[catalogue.Accepted]] = {}
        for answer in rows:
            variety = codes.get(answer.variety_id) if answer.variety_id is not None else None
            found.setdefault(answer.slot, []).append(catalogue.Accepted(answer.answer_text, variety))
        return found

    @cached_property
    def variety_codes(self) -> dict[int, str]:
        rows = self.lesson.course.session.execute(
            select(catalogue.Variety.variety_id, catalogue.Variety.code).where(catalogue.Variety.pack_id == self.lesson.course.pack.pack_id)
        )
        return {variety_id: code for variety_id, code in rows}

    @property
    def variety_code(self) -> str | None:
        return self.variety_codes.get(self.variety_id)

    @cached_property
    def variety_names(self) -> dict[str, str]:
        """The English names of the pack's varieties, by code."""
        rows = self.lesson.course.session.execute(
            select(catalogue.Variety.code, catalogue.Variety.name_en).where(catalogue.Variety.pack_id == self.lesson.course.pack.pack_id)
        )
        return {code: name for code, name in rows}

    def recording(self, content: TypedContent | RetrievalContent, targets: list[CardTarget]) -> MediaRef | None:
        """The recording of the word of a recall card, which comes with its answer (decision record 0010)."""
        if not isinstance(content, RetrievalContent) or content.direction != "recall":
            return None
        item_id = next((target.item_id for target in targets if target.shown_key == content.itemKey), None)
        if item_id is None:
            return None
        word = self.lesson.course.word_media(item_id)
        if word.recording is None or word.recording.audio_sha256 is None:
            return None
        asset = self.lesson.course.media([word.recording.audio_sha256]).get(word.recording.audio_sha256)
        if asset is None:
            return None
        speaker = speaker_of(word.speaker) if word.speaker else None
        return LessonReader(self.lesson.course, self.signer, self.now).media_ref(asset, speaker=speaker)


def preferred(options: Iterable[catalogue.Accepted], variety: str | None) -> str | None:
    """The preferred answer for the learner's variety: the first accepted answer for any variety or for theirs. The
    accepted answers come with the preferred ones first."""
    return next((option.text for option in options if option.variety is None or option.variety == variety), None)


def feedback_of(finding: checking.Finding) -> Feedback:
    """A remark on an answer as the API gives it."""
    return Feedback(
        slot=finding.slot,
        layer=finding.layer,
        errorType=cast(ErrorType | None, finding.error_type),
        message=EnglishFirst(en=finding.message_en, tl=finding.message_tl),
        span=finding.span,
        suggestion=finding.suggestion,
        ruleKey=finding.rule_key,
        stepKey=finding.step_key,
    )


def english_first(text: object) -> EnglishFirst | None:
    if isinstance(text, str):
        return EnglishFirst(en=text, tl=None)
    if isinstance(text, Mapping) and text.get("en"):
        return EnglishFirst(en=text["en"], tl=text.get("tl"))
    return None


# --- the review cards of an answer


@dataclass(frozen=True, slots=True)
class Graded:
    """The answer to one card as franca.memory schedules it."""

    correct: bool
    help_rung: int
    input_mode: memory.InputMode
    latency_ms: int | None
    answered_at: datetime


def infer(connection: Connection, enrolment_id: int, target: CardTarget, answer: Graded) -> memory.InferredGrade:
    kind = memory.CardKind(target.card.direction, answer.input_mode)
    usual = memory.usual_time_ms(connection, enrolment_id, kind, answered_before=answer.answered_at)
    return memory.infer_grade(
        correct=answer.correct, help_rung=answer.help_rung, input_mode=answer.input_mode, latency_ms=answer.latency_ms, usual_time_ms=usual
    )


def scheduled_card(target: CardTarget, grade: int, source: str, changeable: bool, updated: bool, due_at: datetime) -> ScheduledCard:
    return ScheduledCard(
        itemKey=target.shown_key,
        direction=target.card.direction,
        grade=grade,
        gradeSource=cast(Literal["auto", "step_by_step"], source),
        gradeChangeable=changeable,
        scheduleUpdated=updated,
        nextDueAt=iso(due_at),
    )


def schedule_cards(
    connection: Connection, run: study.LessonRun, targets: list[CardTarget], attempt_id: int, answer: Graded, now: datetime
) -> list[ScheduledCard]:
    """Grades and schedules the card of each production target. In learn and redo, the item is met first, so that its
    cards are made (story E05-001). In preview no new card is made, so a target with no card is left out. A card whose grade
    the learner chooses (a choice that is not typed, story E05-011) is left out as well."""
    found = []
    for target in targets:
        if run.mode != "preview":
            memory.meet_item(connection, enrolment_id=run.enrolment_id, item_id=target.item_id, met_at=answer.answered_at)
        card_id = memory.find_card(connection, enrolment_id=run.enrolment_id, item_id=target.item_id, key=target.card)
        grade = infer(connection, run.enrolment_id, target, answer)
        if card_id is None or grade.grade is None or grade.grade_source is None:
            continue
        # A device whose clock is ahead of the server's would give an answer time after the present moment.
        graded = memory.Answer(
            enrolment_id=run.enrolment_id,
            card_id=card_id,
            grade=grade.grade,
            grade_source=grade.grade_source,
            context="lesson",
            reviewed_at=min(answer.answered_at, now),
            attempt_id=attempt_id,
        )
        try:
            result = memory.schedule_answer(connection, graded, now=now)
            updated, changeable, due_at = result.schedule_updated, result.grade_changeable, result.due_at
        except memory.AnswerOutOfOrder:
            # An answer older than the card's last answer is kept as an attempt and leaves the card as it is. Replaying
            # answers given offline is story E05-004.
            updated, changeable, due_at = False, False, memory.stored_card(connection, run.enrolment_id, card_id).due_at
        if due_at is not None:
            found.append(scheduled_card(target, grade.grade, grade.grade_source, changeable, updated, due_at))
    return found


def replayed_cards(
    connection: Connection, run: study.LessonRun, targets: list[CardTarget], attempt_id: int, answer: Graded
) -> list[ScheduledCard]:
    """The cards of an answer that was saved before, as schedule_cards gave them: the cards there were when the answer
    was given, with the grade and the due time from the review log of that moment."""
    reviews = memory.attempt_reviews(connection, attempt_id)
    found = []
    for target in targets:
        card_id = memory.find_card(
            connection, enrolment_id=run.enrolment_id, item_id=target.item_id, key=target.card, made_by=answer.answered_at
        )
        if card_id is None:
            continue
        review = reviews.get(card_id)
        if review is not None:
            state = memory.replay_card(connection, run.enrolment_id, card_id, reviewed_until=review.reviewed_at)
            if state.due_at is not None:
                changeable = review.grade_source != "step_by_step"
                found.append(scheduled_card(target, review.grade, review.grade_source, changeable, True, state.due_at))
            continue
        grade = infer(connection, run.enrolment_id, target, answer)
        if grade.grade is None or grade.grade_source is None:
            continue
        due_at = memory.replay_card(connection, run.enrolment_id, card_id, reviewed_until=answer.answered_at).due_at
        due_at = due_at or memory.stored_card(connection, run.enrolment_id, card_id).due_at
        if due_at is not None:
            found.append(scheduled_card(target, grade.grade, grade.grade_source, False, False, due_at))
    return found


def attempt_item(row: catalogue.Activity, targets: list[CardTarget]) -> tuple[int, memory.Direction]:
    """The item and direction an attempt is saved with: the first card of the answer, or else the activity's grammar
    point or the activity itself, as a recognition."""
    if targets:
        return targets[0].item_id, targets[0].card.direction
    return (row.grammar_item_id if row.grammar_item_id is not None else row.item_id), "recognise"
