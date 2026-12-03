// The retrieval card in the lesson player (story E15-007). The learner recalls the word from the cue and types it.
// The word is not in the lesson: on a recall card its key is opaque, and the card has no recording
// (decision record 0010). So the answer is checked on the server (submitAttempt), and the word is revealed from the
// slot's result, in expected, with the recording in expectedAudio. On a recognition card the cue is the word, the
// learner types its meaning, and the recording is the card's own audio.
//
// The server infers the grade of the word's review card from the answer (franca.memory), so the card has no grade
// buttons. The answer is sent as typed, with the highest rung of the help ladder opened and the times the learner
// started and answered, which are what the grade is inferred from.
import { useMutation } from "@tanstack/react-query";
import { type ReactNode, useRef, useState } from "react";
import type { MediaSource, RetrievalCardProps } from "../../../../contracts/ui/components";
import { type AttemptIn, type AttemptResult, type LessonActivity, submitAttempt } from "../../api/client";
import { RetrievalCard } from "../../components/answers";
import { Text } from "../../components/messages";
import { ActivityHeading } from "./ActivityHeading";
import { useHelpLadders } from "./help-ladders";
import { retryLostConnections } from "./retry";
import { RuleCardDialog } from "./RuleCardDialog";
import { pageText } from "./text";

type RetrievalContent = Extract<LessonActivity["content"], { kind: "retrieval" }>;
type MediaRef = NonNullable<RetrievalContent["picture"]>;

/** The gap of a retrieval card. The API gives the card one gap, and its help is asked for as gap 0. */
const GAP = 0;

/**
 * A message under the activity: there is no run to check answers in, a request failed, or the answer was saved and not
 * checked (verdict not_checked). A retrieval card is graded without the learner rating it (auto_graded in
 * contracts/db/seed.sql), so not_checked is not expected. It is handled as in ChoiceView.tsx.
 */
type Problem = "no_run" | "check_failed" | "help_failed" | "not_checked";

const PROBLEM_TEXT = {
  no_run: "lesson.answer_no_run",
  check_failed: "lesson.check_failed",
  help_failed: "lesson.help_failed",
  not_checked: "lesson.answer_not_checked",
} as const;

export interface RetrievalActivityProps {
  activity: LessonActivity;
  /** The course language from the address, such as fx, for the API. */
  language: string;
  /** The lang attribute of the course language. */
  lang: string;
  /** The UUID of the lesson run, or null when the run could not be started, so answers cannot be checked. */
  runUuid: string | null;
  /** Called when the activity is done in the run: the answer is right, or it came after the answer rung. */
  onDone?: () => void;
  /** The activity's instruction, under the heading, when it has one. */
  instruction?: ReactNode;
}

function now(): string {
  return new Date().toISOString();
}

/** A file from the API as the component takes it. */
function mediaSource(media: MediaRef): MediaSource {
  return { url: media.url, mime: media.mime };
}

/**
 * The picture as the component takes it. The description of a recall card's picture is in English alone (alt.tl is
 * null), and the component's description has an empty course-language text then, so that it shows the English.
 */
function pictureOf(picture: MediaRef): MediaSource {
  const alt = picture.alt;
  if (alt === null || (alt.tl === null && alt.en === null)) return mediaSource(picture);
  return { ...mediaSource(picture), alt: { tl: alt.tl ?? "", ...(alt.en !== null && { en: alt.en }) } };
}

/** The verdict word for the component. The server gives correct for an answer accepted with a slip, which the gap has as almost. */
function verdictOf(result: AttemptResult | null): RetrievalCardProps["verdict"] {
  if (result === null || result.verdict === "not_checked") return null;
  if (result.verdict === "correct" && result.slots.some((slot) => slot.verdict === "almost")) return "almost";
  return result.verdict;
}

/**
 * The word and its recording, when the server gave the word: after a right answer, or after the answer rung. On a
 * recall card the recording comes with the word. On a recognition card it is the card's own.
 */
function answerOf(result: AttemptResult | null, content: RetrievalContent): RetrievalCardProps["answer"] {
  const slot = result?.slots.find((candidate) => candidate.slot === GAP);
  if (!slot || slot.expected === null) return undefined;
  const audio = content.direction === "recall" ? slot.expectedAudio : content.audio;
  return { text: slot.expected, ...(audio && { audio: mediaSource(audio) }) };
}

/** The retrieval card activity: the RetrievalCard component with the answer check and the help ladder from the API. */
export function RetrievalActivity({ activity, language, lang, runUuid, onDone, instruction }: RetrievalActivityProps) {
  const content = activity.content as RetrievalContent;
  const [value, setValue] = useState("");
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  // The grammar point whose rule card is open in the dialog, or null.
  const [ruleCard, setRuleCard] = useState<string | null>(null);
  // When the learner started on the answer.
  const startedAt = useRef(now());

  const check = useMutation({ mutationFn: (attempt: AttemptIn) => submitAttempt(runUuid ?? "", attempt), retry: retryLostConnections });
  const ladders = useHelpLadders(runUuid, activity.id, { onOpened: () => setProblem(null), onFailed: () => setProblem("help_failed") });
  // No rung is left to open (ladder.next is null) when the answer is right or came after the answer rung.
  const isDone = result !== null && result.ladder.next === null;
  const rungs = content.slots.find((slot) => slot.slot === GAP)?.rungs ?? [3];

  const sendAnswer = () => {
    if (check.isPending) return;
    if (runUuid === null) {
      setProblem("no_run");
      return;
    }
    const steps = ladders.pendingSteps();
    // The verdict is taken away while the answer is checked, so that the same verdict is announced again.
    setResult(null);
    check.mutate(
      {
        activityId: activity.id,
        attemptUuid: crypto.randomUUID(),
        inputMode: "typed",
        helpRung: ladders.highestRung([GAP]),
        answers: [{ slot: GAP, text: value }],
        steps,
        startedAt: startedAt.current,
        answeredAt: now(),
      },
      {
        onSuccess: (checked) => {
          setResult(checked);
          setProblem(checked.verdict === "not_checked" ? "not_checked" : null);
          if (checked.ladder.next === null) onDone?.();
          ladders.stepsSent(steps.length);
          startedAt.current = now();
        },
        onError: () => setProblem("check_failed"),
      },
    );
  };

  const answer = answerOf(result, content);
  return (
    <div className="activity">
      <ActivityHeading kind="retrieval" />
      {instruction}
      <RetrievalCard
        direction={content.direction}
        cue={content.cue}
        {...(content.picture && { picture: pictureOf(content.picture) })}
        lang={lang}
        value={value}
        onChange={setValue}
        onCheck={sendAnswer}
        verdict={verdictOf(result)}
        {...(answer && { answer })}
        ladder={ladders.propsFor(GAP, rungs, runUuid === null ? "none" : isDone ? "open" : "all", setRuleCard)}
      />
      <p role="status" className="activity__note">
        {problem && <Text {...pageText(PROBLEM_TEXT[problem])} kind="sentence" />}
      </p>
      <RuleCardDialog language={language} lang={lang} grammarKey={ruleCard} onClose={() => setRuleCard(null)} />
    </div>
  );
}
