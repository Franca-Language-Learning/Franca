// The choice activity in the lesson page (story E15-006): choice, true or false, and structured input. The lesson does
// not say which options are right, so the answer is sent to the server (submitAttempt), and the verdict and the
// result of each option come back from it. The help ladder comes from getHelp, where a choice has its help as gap 0.
import { useRef, useState } from "react";
import type { ChoiceActivityOption, EnglishFirstText, HelpLadderProps, HelpRung } from "../../../../contracts/ui/components";
import { ApiError, type AttemptIn, type AttemptResult, getHelp, type Help, type LessonActivity, submitAttempt } from "../../api/client";
import { ChoiceActivity } from "../../components/answers";
import { Text } from "../../components/messages";
import { ActivityHeading } from "./ActivityHeading";
import { pageText } from "./text";

type ChoiceContent = Extract<LessonActivity["content"], { kind: "choice" }>;

export interface ChoiceViewProps {
  activity: LessonActivity;
  /** The lang attribute of the course language. */
  lang: string;
  /** The UUID of the lesson run, or null when the run could not be started. */
  runUuid: string | null;
}

/** A message under the activity. not_marked: the activity type is not marked automatically (verdict not_checked). */
type Problem = "no_run" | "check_failed" | "help_failed" | "not_marked";

const PROBLEM_TEXT = {
  no_run: "choice.no_run",
  check_failed: "choice.check_failed",
  help_failed: "choice.help_failed",
  not_marked: "choice.not_marked",
} as const;

/** The help that the learner has opened, as the help ladder shows it. */
interface OpenHelp {
  hint?: EnglishFirstText;
  steps?: Omit<NonNullable<HelpLadderProps["steps"]>[number], "chosenOutcomeNo">[];
  answer?: NonNullable<HelpLadderProps["answer"]>;
}

const LOST_CONNECTION_TRIES = 3;

function now(): string {
  return new Date().toISOString();
}

/** Sends a request again after a lost connection, and not after an answer from the server. An answer is sent with the
 * same attemptUuid each time, so the server saves it once. */
async function withRetries<T>(send: () => Promise<T>): Promise<T> {
  for (let tries = 1; ; tries += 1) {
    try {
      return await send();
    } catch (error) {
      if (error instanceof ApiError || tries >= LOST_CONNECTION_TRIES) throw error;
    }
  }
}

function englishFirst(text: { en: string; tl: string | null }): EnglishFirstText {
  return text.tl === null ? { en: text.en } : { en: text.en, tl: text.tl };
}

/** The content of a rung, in the shape of the help ladder's props. */
function openedHelp({ content }: Help): OpenHelp {
  switch (content.kind) {
    case "hint":
      return { hint: englishFirst(content.text) };
    case "steps":
      return {
        steps: content.steps.map((step) => ({
          key: step.key,
          question: englishFirst(step.question),
          outcomes: step.outcomes.map((outcome) => ({ no: outcome.no, answer: englishFirst(outcome.answer) })),
          expectedOutcomeNo: step.expectedOutcomeNo,
        })),
      };
    case "answer":
      return { answer: { text: content.answer, alsoAccepted: content.alsoAccepted, ...(content.note && { note: englishFirst(content.note) }) } };
  }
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
export function ChoiceView({ activity, lang, runUuid }: ChoiceViewProps) {
  const content = activity.content as ChoiceContent;
  const [selected, setSelected] = useState<number[]>([]);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [rung, setRung] = useState<0 | HelpRung>(0);
  const [help, setHelp] = useState<OpenHelp>({});
  const [stepChoices, setStepChoices] = useState<Readonly<Record<string, number>>>({});
  const [problem, setProblem] = useState<Problem | null>(null);
  // The selection now, so that a result that comes back after the learner has changed the answer is not shown.
  const current = useRef<number[]>([]);
  const checking = useRef(false);
  const startedAt = useRef(now());

  const change = (chosen: number[]) => {
    current.current = chosen;
    setSelected(chosen);
    setResult(null);
    setProblem((before) => (before === "no_run" || before === "help_failed" ? before : null));
  };

  const check = async () => {
    if (checking.current || selected.length === 0) return;
    if (runUuid === null) {
      setProblem("no_run");
      return;
    }
    checking.current = true;
    // The verdict is taken away while the answer is checked, so that the same verdict is announced again.
    setResult(null);
    setProblem(null);
    const sent = [...selected];
    const attempt: AttemptIn = {
      activityId: activity.id,
      attemptUuid: crypto.randomUUID(),
      inputMode: "tapped",
      helpRung: rung,
      startedAt: startedAt.current,
      answeredAt: now(),
      choices: sent,
      steps: (help.steps ?? []).flatMap((step) => {
        const outcomeNo = stepChoices[step.key];
        return outcomeNo === undefined ? [] : [{ stepKey: step.key, outcomeNo }];
      }),
    };
    try {
      const answered = await withRetries(() => submitAttempt(runUuid, attempt));
      startedAt.current = now();
      if (!sameChoice(current.current, sent)) return;
      setResult(answered);
      if (answered.verdict === "not_checked") setProblem("not_marked");
    } catch {
      setProblem("check_failed");
    } finally {
      checking.current = false;
    }
  };

  const open = async (next: HelpRung) => {
    if (runUuid === null) {
      setProblem("no_run");
      return;
    }
    try {
      const opened = await withRetries(() => getHelp(runUuid, activity.id, next, 0));
      setHelp((before) => ({ ...before, ...openedHelp(opened) }));
      setRung((before) => (next > before ? next : before));
      // The next answer is checked with the new rung, so the verdict of the last wrong answer is taken away.
      setResult((before) => (before?.verdict === "wrong" ? null : before));
      setProblem((before) => (before === "help_failed" ? null : before));
    } catch {
      setProblem("help_failed");
    }
  };

  const verdict = result?.verdict === "correct" || result?.verdict === "wrong" ? result.verdict : null;
  const ladder: HelpLadderProps = {
    rung,
    available: content.rungs,
    onOpen: (next) => void open(next),
    ...(help.hint && { hint: help.hint }),
    ...(help.steps && {
      steps: help.steps.map((step) => {
        const chosenOutcomeNo = stepChoices[step.key];
        return chosenOutcomeNo === undefined ? step : { ...step, chosenOutcomeNo };
      }),
    }),
    onChooseOutcome: (stepKey, outcomeNo) => setStepChoices((before) => ({ ...before, [stepKey]: outcomeNo })),
    ...(help.answer && { answer: help.answer }),
  };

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
        onCheck={() => void check()}
        verdict={verdict}
        ladder={ladder}
      />
      <p role="status" className="activity__note">
        {problem && <Text {...pageText(PROBLEM_TEXT[problem])} kind="sentence" />}
      </p>
    </div>
  );
}
