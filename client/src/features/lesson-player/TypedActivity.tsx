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
import type { AnswerRemark, EnglishFirstText, HelpLadderProps, HelpRung, TypedAnswerProps } from "../../../../contracts/ui/components";
import { type AttemptIn, type AttemptResult, getHelp, type Help, type LessonActivity, submitAttempt } from "../../api/client";
import { TypedAnswer } from "../../components/answers";
import { Button, Dialog } from "../../components/controls";
import { Text } from "../../components/messages";
import { ActivityHeading } from "./ActivityHeading";
import { retryLostConnections } from "./retry";
import { RuleCardActivity } from "./RuleCardActivity";
import { pageText } from "./text";

type TypedContent = Extract<LessonActivity["content"], { kind: "typed" }>;
type HelpContent = Help["content"];
type StepsContent = Extract<HelpContent, { kind: "steps" }>;
type StepAnswer = NonNullable<AttemptIn["steps"]>[number];

/** What a gap's help ladder has: the highest rung open, the content of each open rung, and the outcomes chosen. */
interface LadderState {
  rung: 0 | HelpRung;
  hint?: Extract<HelpContent, { kind: "hint" }>;
  steps?: StepsContent;
  answer?: Extract<HelpContent, { kind: "answer" }>;
  /** The outcome chosen for each rule step, by step key. */
  chosen: Readonly<Record<string, number>>;
}

const CLOSED: LadderState = { rung: 0, chosen: {} };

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

/** Text from the API that is in English, with the course language or null, as the components take it. */
function englishFirst(text: { en: string; tl: string | null }): EnglishFirstText {
  return text.tl === null ? { en: text.en } : { en: text.en, tl: text.tl };
}

function gapsOf(content: TypedContent): number[] {
  return content.segments.flatMap((segment) => (segment.slot === null ? [] : [segment.slot]));
}

/** The ladder with the content of a rung that the API gave. The rung that is open is the highest one asked for. */
function withRung(ladder: LadderState, rung: HelpRung, content: HelpContent): LadderState {
  const open = Math.max(ladder.rung, rung) as HelpRung;
  return { ...ladder, rung: open, [content.kind]: content };
}

/** The props of a gap's ladder for the component. When the activity is done, no rung above the open ones is offered. */
function ladderProps(
  ladder: LadderState,
  rungs: readonly HelpRung[],
  isDone: boolean,
  onOpen: (rung: HelpRung) => void,
  onChooseOutcome: (stepKey: string, outcomeNo: number) => void,
  onOpenRuleCard: (grammarKey: string) => void,
): HelpLadderProps {
  const grammarKey = ladder.answer?.grammarKey;
  return {
    rung: ladder.rung,
    available: isDone ? rungs.filter((rung) => rung <= ladder.rung) : rungs,
    onOpen,
    hint: ladder.hint && englishFirst(ladder.hint.text),
    steps: ladder.steps?.steps.map((step) => ({
      key: step.key,
      question: englishFirst(step.question),
      outcomes: step.outcomes.map((outcome) => ({ no: outcome.no, answer: englishFirst(outcome.answer) })),
      expectedOutcomeNo: step.expectedOutcomeNo,
      chosenOutcomeNo: ladder.chosen[step.key],
    })),
    onChooseOutcome,
    answer: ladder.answer && {
      text: ladder.answer.answer,
      alsoAccepted: ladder.answer.alsoAccepted,
      ...(ladder.answer.note && { note: englishFirst(ladder.answer.note) }),
    },
    ...(grammarKey && { onOpenRuleCard: () => onOpenRuleCard(grammarKey) }),
  };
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
  const [ladders, setLadders] = useState<Readonly<Record<number, LadderState>>>({});
  const [problem, setProblem] = useState<Problem | null>(null);
  // The grammar point whose rule card is open in the dialog, or null.
  const [ruleCard, setRuleCard] = useState<string | null>(null);
  // The step by step answers given since the last answer was sent, in order, and when the learner started on the answer.
  const stepAnswers = useRef<StepAnswer[]>([]);
  const startedAt = useRef(now());

  const check = useMutation({ mutationFn: (attempt: AttemptIn) => submitAttempt(runUuid ?? "", attempt), retry: retryLostConnections });
  const help = useMutation({
    mutationFn: ({ rung, slot }: { rung: HelpRung; slot: number }) => getHelp(runUuid ?? "", activity.id, rung, slot),
    retry: retryLostConnections,
  });

  const ladderOf = (slot: number) => ladders[slot] ?? CLOSED;
  const highestRung = Math.max(0, ...gaps.map((slot) => ladderOf(slot).rung));
  // No rung is left to open (ladder.next is null) when the answer is right or came after the answer rung. The activity
  // is then done in the run.
  const isDone = result !== null && result.ladder.next === null;

  const sendAnswer = () => {
    if (runUuid === null) {
      setProblem("no_run");
      return;
    }
    const answers = gaps.map((slot) => ({ slot, text: values[slot] ?? "" }));
    const steps = [...stepAnswers.current];
    const answered = { ...values };
    check.mutate(
      { activityId: activity.id, attemptUuid: crypto.randomUUID(), inputMode: "typed", helpRung: highestRung, answers, steps, startedAt: startedAt.current, answeredAt: now() },
      {
        onSuccess: (checkedResult) => {
          setResult(checkedResult);
          setChecked(answered);
          setProblem(null);
          if (checkedResult.ladder.next === null) onDone?.();
          stepAnswers.current = stepAnswers.current.slice(steps.length);
          startedAt.current = now();
        },
        onError: () => setProblem("check_failed"),
      },
    );
  };

  const openRung = (slot: number) => (rung: HelpRung) => {
    if (runUuid === null || help.isPending) return;
    help.mutate(
      { rung, slot },
      {
        onSuccess: ({ content: rungContent }) => {
          setLadders((before) => ({ ...before, [slot]: withRung(before[slot] ?? CLOSED, rung, rungContent) }));
          setProblem(null);
        },
        onError: () => setProblem("help_failed"),
      },
    );
  };

  const chooseOutcome = (slot: number) => (stepKey: string, outcomeNo: number) => {
    if (ladderOf(slot).chosen[stepKey] !== undefined) return;
    stepAnswers.current.push({ stepKey, outcomeNo });
    setLadders((before) => {
      const ladder = before[slot] ?? CLOSED;
      return { ...before, [slot]: { ...ladder, chosen: { ...ladder.chosen, [stepKey]: outcomeNo } } };
    });
  };

  const ladderPropsBySlot: Record<number, HelpLadderProps> = {};
  if (runUuid !== null) {
    for (const { slot, rungs } of content.slots) {
      ladderPropsBySlot[slot] = ladderProps(ladderOf(slot), rungs, isDone, openRung(slot), chooseOutcome(slot), setRuleCard);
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
      <Dialog title={pageText("activity.rule_card")} isOpen={ruleCard !== null} onClose={() => setRuleCard(null)}>
        {ruleCard !== null && <RuleCardActivity language={language} grammarKey={ruleCard} lang={lang} heading={null} inDialog />}
        <Button label={pageText("lesson.close_rule_card")} variant="secondary" onPress={() => setRuleCard(null)} />
      </Dialog>
    </div>
  );
}
