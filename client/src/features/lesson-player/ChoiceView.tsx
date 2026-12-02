// The choice activity in the lesson page (story E15-006): choice, true or false, and structured input. The lesson does
// not say which options are right, so the answer is sent to the server (submitAttempt), and the verdict and the
// result of each option come back from it. The help ladder comes from getHelp, where a choice has its help as gap 0.
// Nothing is saved when a rung opens, so the highest rung open and the step by step answers are sent with the next
// answer, as in TypedActivity.tsx. When the answer on the last rung links to a grammar point, the learner can open its
// rule card in a dialog (story E15-004).
import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import type { ChoiceActivityOption, EnglishFirstText, HelpLadderProps, HelpRung } from "../../../../contracts/ui/components";
import { type AttemptIn, type AttemptResult, getHelp, type Help, type LessonActivity, submitAttempt } from "../../api/client";
import { ChoiceActivity } from "../../components/answers";
import { Button, Dialog } from "../../components/controls";
import { Text } from "../../components/messages";
import { ActivityHeading } from "./ActivityHeading";
import { retryLostConnections } from "./retry";
import { RuleCardActivity } from "./RuleCardActivity";
import { pageText } from "./text";

type ChoiceContent = Extract<LessonActivity["content"], { kind: "choice" }>;
type HelpContent = Help["content"];
type StepAnswer = NonNullable<AttemptIn["steps"]>[number];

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

/** What the ladder has: the highest rung open, the content of each open rung, and the outcome chosen for each step. */
interface LadderState {
  rung: 0 | HelpRung;
  hint?: Extract<HelpContent, { kind: "hint" }>;
  steps?: Extract<HelpContent, { kind: "steps" }>;
  answer?: Extract<HelpContent, { kind: "answer" }>;
  chosen: Readonly<Record<string, number>>;
}

const CLOSED: LadderState = { rung: 0, chosen: {} };

function now(): string {
  return new Date().toISOString();
}

function englishFirst(text: { en: string; tl: string | null }): EnglishFirstText {
  return text.tl === null ? { en: text.en } : { en: text.en, tl: text.tl };
}

/** The props of the ladder for the component. Without a run there is no help, and when the activity is done, no rung above the open ones is offered. */
function ladderProps(
  ladder: LadderState,
  rungs: readonly HelpRung[],
  offered: "all" | "open" | "none",
  onOpen: (rung: HelpRung) => void,
  onChooseOutcome: (stepKey: string, outcomeNo: number) => void,
  onOpenRuleCard: (grammarKey: string) => void,
): HelpLadderProps {
  const grammarKey = ladder.answer?.grammarKey;
  const available = offered === "all" ? rungs : offered === "open" ? rungs.filter((rung) => rung <= ladder.rung) : [];
  return {
    rung: ladder.rung,
    available,
    onOpen,
    ...(ladder.hint && { hint: englishFirst(ladder.hint.text) }),
    ...(ladder.steps && {
      steps: ladder.steps.steps.map((step) => ({
        key: step.key,
        question: englishFirst(step.question),
        outcomes: step.outcomes.map((outcome) => ({ no: outcome.no, answer: englishFirst(outcome.answer) })),
        expectedOutcomeNo: step.expectedOutcomeNo,
        ...(ladder.chosen[step.key] !== undefined && { chosenOutcomeNo: ladder.chosen[step.key] }),
      })),
    }),
    onChooseOutcome,
    ...(ladder.answer && {
      answer: {
        text: ladder.answer.answer,
        alsoAccepted: ladder.answer.alsoAccepted,
        ...(ladder.answer.note && { note: englishFirst(ladder.answer.note) }),
      },
    }),
    ...(grammarKey && { onOpenRuleCard: () => onOpenRuleCard(grammarKey) }),
  };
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
  const [ladder, setLadder] = useState<LadderState>(CLOSED);
  const [problem, setProblem] = useState<Problem | null>(null);
  // The grammar point whose rule card is open in the dialog, or null.
  const [ruleCard, setRuleCard] = useState<string | null>(null);
  // Whether the run has the activity as done, after which no rung above the open ones is offered.
  const [isDone, setDone] = useState(false);
  // The selection now, so that a result that comes back after the learner has changed the answer is not shown.
  const current = useRef<number[]>([]);
  // The step by step answers given since the last answer was sent, in order, and when the learner started on the answer.
  const stepAnswers = useRef<StepAnswer[]>([]);
  const startedAt = useRef(now());

  const check = useMutation({ mutationFn: (attempt: AttemptIn) => submitAttempt(runUuid ?? "", attempt), retry: retryLostConnections });
  const help = useMutation({ mutationFn: (rung: HelpRung) => getHelp(runUuid ?? "", activity.id, rung, 0), retry: retryLostConnections });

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
    const steps = [...stepAnswers.current];
    check.mutate(
      { activityId: activity.id, attemptUuid: crypto.randomUUID(), inputMode: "tapped", helpRung: ladder.rung, choices: sent, steps, startedAt: startedAt.current, answeredAt: now() },
      {
        onSuccess: (answered) => {
          stepAnswers.current = stepAnswers.current.slice(steps.length);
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

  const openRung = (rung: HelpRung) => {
    if (runUuid === null || help.isPending) return;
    help.mutate(rung, {
      onSuccess: ({ content: rungContent }) => {
        setLadder((before) => ({ ...before, rung: Math.max(before.rung, rung) as HelpRung, [rungContent.kind]: rungContent }));
        // The next answer is checked with the new rung, so the verdict of the last wrong answer is taken away.
        setResult((before) => (before?.verdict === "wrong" ? null : before));
        setProblem((before) => (before === "help_failed" ? null : before));
      },
      onError: () => setProblem("help_failed"),
    });
  };

  const chooseOutcome = (stepKey: string, outcomeNo: number) => {
    if (ladder.chosen[stepKey] !== undefined) return;
    stepAnswers.current.push({ stepKey, outcomeNo });
    setLadder((before) => ({ ...before, chosen: { ...before.chosen, [stepKey]: outcomeNo } }));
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
        ladder={ladderProps(ladder, content.rungs, offered, openRung, chooseOutcome, setRuleCard)}
      />
      <p role="status" className="activity__note">
        {problem && <Text {...pageText(PROBLEM_TEXT[problem])} kind="sentence" />}
      </p>
      <Dialog title={pageText("activity.rule_card")} isOpen={ruleCard !== null} onClose={() => setRuleCard(null)}>
        {ruleCard !== null && <RuleCardActivity language={language} grammarKey={ruleCard} lang={lang} heading={null} inDialog />}
        <Button label={pageText("lesson.close_rule_card")} variant="secondary" onPress={() => setRuleCard(null)} />
      </Dialog>
    </div>
  );
}
