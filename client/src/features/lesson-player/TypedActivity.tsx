// The typed answer in the lesson player (story E15-005). The learner types into the gaps and checks the answer with
// Enter or the Check button. The answer is checked on the server (submitAttempt), because the answers of the gaps are
// not in the lesson: their items have opaque keys (decision record 0010). The help ladder of each gap has three rungs
// (story E07-008), and each rung is asked for when the learner opens it (getHelp). Nothing is saved when a rung opens,
// so the highest rung open and the step by step answers are sent with the next answer.
//
// When the answer on the last rung links to a grammar point, the learner can open its rule card in a dialog (story
// E15-004).
//
// "Explain my answer" (TypedAnswerProps.onExplain) belongs to story E07-004, which has no route yet, so it is not here.
import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import type { AnswerRemark, HelpLadderProps, TypedAnswerProps } from "../../../../contracts/ui/components";
import { type AttemptIn, type AttemptResult, type LessonActivity, submitAttempt } from "../../api/client";
import { TypedAnswer } from "../../components/answers";
import { Text } from "../../components/messages";
import { ActivityHeading } from "./ActivityHeading";
import { englishFirst, useHelpLadders } from "./help-ladders";
import { retryLostConnections } from "./retry";
import { RuleCardDialog } from "./RuleCardDialog";
import { pageText } from "./text";

type TypedContent = Extract<LessonActivity["content"], { kind: "typed" }>;

/** Why the activity cannot go on as normal: there is no run to check answers in, or a request failed. */
type Problem = "no_run" | "check_failed" | "help_failed";

const PROBLEM_TEXT = {
  no_run: "lesson.typed_no_run",
  check_failed: "lesson.typed_check_failed",
  help_failed: "lesson.typed_help_failed",
} as const;

export interface TypedActivityProps {
  activity: LessonActivity;
  /** The course language from the address, such as fx, for the API. */
  language: string;
  /** The lang attribute of the course language. */
  lang: string;
  /** The UUID of the lesson run, or null when the run could not be started, so answers cannot be checked. */
  runUuid: string | null;
  /** Called when the activity is done in the run: the answer is right, or it came after the answer rung. */
  onDone?: () => void;
}

function now(): string {
  return new Date().toISOString();
}

function gapsOf(content: TypedContent): number[] {
  return content.segments.flatMap((segment) => (segment.slot === null ? [] : [segment.slot]));
}

/**
 * The checker's remarks. A remark's span points into the answer that was checked, so it is left out for a gap that
 * the learner has changed since.
 */
function remarksOf(result: AttemptResult | null, checked: Readonly<Record<number, string>>, values: Readonly<Record<number, string>>): AnswerRemark[] {
  return (result?.feedback ?? []).map((feedback) => ({
    slot: feedback.slot,
    message: englishFirst(feedback.message),
    ...(feedback.span && checked[feedback.slot] === values[feedback.slot] && { span: feedback.span }),
    ...(feedback.errorType && { errorType: feedback.errorType }),
  }));
}

/** The preferred answer of each gap that the server gave and that differs from what the learner typed. */
function expectedOf(result: AttemptResult | null, checked: Readonly<Record<number, string>>): Record<number, string> {
  const expected: Record<number, string> = {};
  for (const slot of result?.slots ?? []) {
    if (slot.expected !== null && slot.expected !== (checked[slot.slot] ?? "").trim()) expected[slot.slot] = slot.expected;
  }
  return expected;
}

/**
 * The verdict word for the component. The server gives correct for the whole answer when each gap is correct or
 * almost, so the answer is almost when one of its gaps is.
 */
function verdictOf(result: AttemptResult | null): TypedAnswerProps["verdict"] {
  if (result === null || result.verdict === "not_checked") return null;
  if (result.verdict === "correct" && result.slots.some((slot) => slot.verdict === "almost")) return "almost";
  return result.verdict;
}

/** The typed answer activity: the TypedAnswer component with the answer check and the help ladder from the API. */
export function TypedActivity({ activity, language, lang, runUuid, onDone }: TypedActivityProps) {
  const content = activity.content as TypedContent;
  const gaps = gapsOf(content);
  const [values, setValues] = useState<Readonly<Record<number, string>>>({});
  // The values of the answer that was checked last, for the spans of the remarks.
  const [checked, setChecked] = useState<Readonly<Record<number, string>>>({});
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  // The grammar point whose rule card is open in the dialog, or null.
  const [ruleCard, setRuleCard] = useState<string | null>(null);
  // When the learner started on the answer.
  const startedAt = useRef(now());

  const check = useMutation({ mutationFn: (attempt: AttemptIn) => submitAttempt(runUuid ?? "", attempt), retry: retryLostConnections });
  const ladders = useHelpLadders(runUuid, activity.id, { onOpened: () => setProblem(null), onFailed: () => setProblem("help_failed") });
  // No rung is left to open (ladder.next is null) when the answer is right or came after the answer rung. The activity
  // is then done in the run.
  const isDone = result !== null && result.ladder.next === null;

  const sendAnswer = () => {
    if (runUuid === null) {
      setProblem("no_run");
      return;
    }
    const answers = gaps.map((slot) => ({ slot, text: values[slot] ?? "" }));
    const steps = ladders.pendingSteps();
    const answered = { ...values };
    check.mutate(
      { activityId: activity.id, attemptUuid: crypto.randomUUID(), inputMode: "typed", helpRung: ladders.highestRung(gaps), answers, steps, startedAt: startedAt.current, answeredAt: now() },
      {
        onSuccess: (checkedResult) => {
          setResult(checkedResult);
          setChecked(answered);
          setProblem(null);
          if (checkedResult.ladder.next === null) onDone?.();
          ladders.stepsSent(steps.length);
          startedAt.current = now();
        },
        onError: () => setProblem("check_failed"),
      },
    );
  };

  const ladderPropsBySlot: Record<number, HelpLadderProps> = {};
  if (runUuid !== null) {
    for (const { slot, rungs } of content.slots) {
      ladderPropsBySlot[slot] = ladders.propsFor(slot, rungs, isDone ? "open" : "all", setRuleCard);
    }
  }

  return (
    <div className="activity">
      <ActivityHeading kind="typed" />
      <TypedAnswer
        {...(activity.prompt && { prompt: activity.prompt })}
        segments={content.segments.map((segment) => (segment.slot === null ? { text: segment.text ?? "" } : { slot: segment.slot }))}
        {...(content.en && { sentenceEnglish: content.en })}
        lang={lang}
        values={values}
        onChange={(slot, value) => setValues((before) => ({ ...before, [slot]: value }))}
        onCheck={sendAnswer}
        isChecking={check.isPending}
        verdict={verdictOf(result)}
        expected={expectedOf(result, checked)}
        remarks={remarksOf(result, checked, values)}
        ladders={ladderPropsBySlot}
      />
      <p role="status" className="activity__note">
        {problem && <Text {...pageText(PROBLEM_TEXT[problem])} kind="sentence" />}
      </p>
      <RuleCardDialog language={language} lang={lang} grammarKey={ruleCard} onClose={() => setRuleCard(null)} />
    </div>
  );
}
