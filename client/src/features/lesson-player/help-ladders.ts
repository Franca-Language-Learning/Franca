// The help ladders of an activity that takes an answer (story E07-008), as the lesson player keeps them. A rung is
// asked for with getHelp when the learner opens it. Nothing is saved when a rung opens, so the highest rung open and
// the step by step answers are sent with the next answer. The typed answer (TypedActivity.tsx) has a ladder for each
// gap. The choice (ChoiceView.tsx) and the retrieval card (RetrievalActivity.tsx) have one ladder, asked for as gap 0.
import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import type { EnglishFirstText, HelpLadderProps, HelpRung } from "../../../../contracts/ui/components";
import { type AttemptIn, getHelp, type Help } from "../../api/client";
import { retryLostConnections } from "./retry";

type HelpContent = Help["content"];
export type StepAnswer = NonNullable<AttemptIn["steps"]>[number];

/** What a gap's help ladder has: the highest rung open, the content of each open rung, and the outcomes chosen. */
export interface LadderState {
  rung: 0 | HelpRung;
  hint?: Extract<HelpContent, { kind: "hint" }>;
  steps?: Extract<HelpContent, { kind: "steps" }>;
  answer?: Extract<HelpContent, { kind: "answer" }>;
  /** The outcome chosen for each rule step, by step key. */
  chosen: Readonly<Record<string, number>>;
}

const CLOSED: LadderState = { rung: 0, chosen: {} };

/**
 * Which rungs the component offers. all: the rungs the gap has. open: the rungs that are open, when the activity is
 * done. none: no rung, when there is no run to ask for help in.
 */
export type OfferedRungs = "all" | "open" | "none";

/** Text from the API that is in English, with the course language or null, as the components take it. */
export function englishFirst(text: { en: string; tl: string | null }): EnglishFirstText {
  return text.tl === null ? { en: text.en } : { en: text.en, tl: text.tl };
}

/** The ladder with the content of a rung that the API gave. The rung that is open is the highest one asked for. */
function withRung(ladder: LadderState, rung: HelpRung, content: HelpContent): LadderState {
  const open = Math.max(ladder.rung, rung) as HelpRung;
  return { ...ladder, rung: open, [content.kind]: content };
}

/** The props of a gap's ladder for the HelpLadder component. */
function ladderProps(
  ladder: LadderState,
  rungs: readonly HelpRung[],
  offered: OfferedRungs,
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

export interface HelpLadderCallbacks {
  /** Called when a rung that the learner opened has come from the API. */
  onOpened: () => void;
  /** Called when a rung could not be loaded. */
  onFailed: () => void;
}

/** The help ladders of the activity's gaps in a run, with the step by step answers to send with the next answer. */
export function useHelpLadders(runUuid: string | null, activityId: string, { onOpened, onFailed }: HelpLadderCallbacks) {
  const [ladders, setLadders] = useState<Readonly<Record<number, LadderState>>>({});
  // The step by step answers given since the last answer was sent, in order.
  const stepAnswers = useRef<StepAnswer[]>([]);
  const help = useMutation({
    mutationFn: ({ rung, slot }: { rung: HelpRung; slot: number }) => getHelp(runUuid ?? "", activityId, rung, slot),
    retry: retryLostConnections,
  });

  const ladderOf = (slot: number) => ladders[slot] ?? CLOSED;

  const open = (slot: number) => (rung: HelpRung) => {
    if (runUuid === null || help.isPending) return;
    help.mutate(
      { rung, slot },
      {
        onSuccess: ({ content }) => {
          setLadders((before) => ({ ...before, [slot]: withRung(before[slot] ?? CLOSED, rung, content) }));
          onOpened();
        },
        onError: onFailed,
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

  return {
    /** The highest rung open on any of the gaps, which is sent with the answer. */
    highestRung: (slots: readonly number[]) => Math.max(0, ...slots.map((slot) => ladderOf(slot).rung)) as 0 | HelpRung,
    /** The step by step answers to send with the next answer. */
    pendingSteps: (): StepAnswer[] => [...stepAnswers.current],
    /** Removes the first count step by step answers, which went with an answer that the server has. */
    stepsSent: (count: number) => {
      stepAnswers.current = stepAnswers.current.slice(count);
    },
    /** The props of a gap's ladder for the HelpLadder component. */
    propsFor: (slot: number, rungs: readonly HelpRung[], offered: OfferedRungs, onOpenRuleCard: (grammarKey: string) => void) =>
      ladderProps(ladderOf(slot), rungs, offered, open(slot), chooseOutcome(slot), onOpenRuleCard),
  };
}
