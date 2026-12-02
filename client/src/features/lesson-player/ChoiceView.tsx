// The choice activity in the lesson page (story E15-006): choice, true or false, and structured input. The lesson does
// not say which options are right, so the answer is sent to the server (submitAttempt), and the verdict and the
// result of each option come back from it. The help ladder comes from getHelp, where a choice has its help as gap 0.
// Nothing is saved when a rung opens, so the highest rung open and the step by step answers are sent with the next
// answer, as in TypedActivity.tsx (help-ladders.ts). When the answer on the last rung links to a grammar point, the learner can open its
// rule card in a dialog (story E15-004).
import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import type { ChoiceActivityOption } from "../../../../contracts/ui/components";
import { type AttemptIn, type AttemptResult, type LessonActivity, submitAttempt } from "../../api/client";
import { ChoiceActivity } from "../../components/answers";
import { Text } from "../../components/messages";
import { ActivityHeading } from "./ActivityHeading";
import { englishFirst, useHelpLadders } from "./help-ladders";
import { retryLostConnections } from "./retry";
import { RuleCardDialog } from "./RuleCardDialog";
import { pageText } from "./text";

type ChoiceContent = Extract<LessonActivity["content"], { kind: "choice" }>;

/** The gap that the help of a choice is asked for as. */
const GAP = 0;

export interface ChoiceViewProps {
  activity: LessonActivity;
  /** The course language from the address, such as fx, for the API. */
  language: string;
  /** The lang attribute of the course language. */
  lang: string;
  /** The UUID of the lesson run, or null when the run could not be started, so answers cannot be checked. */
  runUuid: string | null;
  /** Called when the activity is done in the run: the answer is right, came after the answer rung, or is not checked. */
  onDone?: () => void;
}

/** A message under the activity. not_checked: the activity type is not checked automatically (verdict not_checked). */
type Problem = "no_run" | "check_failed" | "help_failed" | "not_checked";

const PROBLEM_TEXT = {
  no_run: "lesson.answer_no_run",
  check_failed: "lesson.check_failed",
  help_failed: "lesson.help_failed",
  not_checked: "lesson.answer_not_checked",
} as const;

function now(): string {
  return new Date().toISOString();
}

/** The options with the results that the server gave. While the answer is wrong and there is more help, the server
 * gives the results of the chosen options only. */
function optionsWithResults(content: ChoiceContent, result: AttemptResult | null): ChoiceActivityOption[] {
  const results = new Map(result?.choices.map((choice) => [choice.no, choice]));
  return content.options.map(({ no, text }) => {
    const found = results.get(no);
    if (!found) return { no, text };
    return { no, text, result: { correct: found.correct, ...(found.feedback && { feedback: englishFirst(found.feedback) }) } };
  });
}

const sameChoice = (a: readonly number[], b: readonly number[]) => a.length === b.length && a.every((no, index) => no === b[index]);

/** The choice activity with its answer, its result and its help ladder kept in the page. */
export function ChoiceView({ activity, language, lang, runUuid, onDone }: ChoiceViewProps) {
  const content = activity.content as ChoiceContent;
  const [selected, setSelected] = useState<number[]>([]);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  // The grammar point whose rule card is open in the dialog, or null.
  const [ruleCard, setRuleCard] = useState<string | null>(null);
  // Whether the run has the activity as done, after which no rung above the open ones is offered.
  const [isDone, setDone] = useState(false);
  // The selection now, so that a result that comes back after the learner has changed the answer is not shown.
  const current = useRef<number[]>([]);
  // When the learner started on the answer.
  const startedAt = useRef(now());

  const check = useMutation({ mutationFn: (attempt: AttemptIn) => submitAttempt(runUuid ?? "", attempt), retry: retryLostConnections });
  const ladders = useHelpLadders(runUuid, activity.id, {
    onOpened: () => {
      // The next answer is checked with the new rung, so the verdict of the last wrong answer is taken away.
      setResult((before) => (before?.verdict === "wrong" ? null : before));
      setProblem((before) => (before === "help_failed" ? null : before));
    },
    onFailed: () => setProblem("help_failed"),
  });

  const change = (chosen: number[]) => {
    current.current = chosen;
    setSelected(chosen);
    setResult(null);
    setProblem((before) => (before === "no_run" || before === "help_failed" ? before : null));
  };

  const sendAnswer = () => {
    if (check.isPending || selected.length === 0) return;
    if (runUuid === null) {
      setProblem("no_run");
      return;
    }
    // The verdict is taken away while the answer is checked, so that the same verdict is announced again.
    setResult(null);
    setProblem(null);
    const sent = [...selected];
    const steps = ladders.pendingSteps();
    check.mutate(
      { activityId: activity.id, attemptUuid: crypto.randomUUID(), inputMode: "tapped", helpRung: ladders.highestRung([GAP]), choices: sent, steps, startedAt: startedAt.current, answeredAt: now() },
      {
        onSuccess: (answered) => {
          ladders.stepsSent(steps.length);
          startedAt.current = now();
          if (answered.ladder.next === null) {
            setDone(true);
            onDone?.();
          }
          if (!sameChoice(current.current, sent)) return;
          setResult(answered);
          if (answered.verdict === "not_checked") setProblem("not_checked");
        },
        onError: () => setProblem("check_failed"),
      },
    );
  };

  const verdict = result?.verdict === "correct" || result?.verdict === "wrong" ? result.verdict : null;
  const offered = runUuid === null ? "none" : isDone ? "open" : "all";

  return (
    <div className="activity">
      <ActivityHeading kind="choice" />
      <ChoiceActivity
        {...(activity.prompt && { prompt: activity.prompt })}
        options={optionsWithResults(content, result)}
        multiple={content.multiple}
        lang={lang}
        selected={selected}
        onChange={change}
        onCheck={sendAnswer}
        verdict={verdict}
        ladder={ladders.propsFor(GAP, content.rungs, offered, setRuleCard)}
      />
      <p role="status" className="activity__note">
        {problem && <Text {...pageText(PROBLEM_TEXT[problem])} kind="sentence" />}
      </p>
      <RuleCardDialog language={language} lang={lang} grammarKey={ruleCard} onClose={() => setRuleCard(null)} />
    </div>
  );
}
