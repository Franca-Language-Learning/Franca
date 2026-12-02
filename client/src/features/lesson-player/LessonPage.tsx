import { useMutation, useQuery } from "@tanstack/react-query";
import { Link as RouterLink, useNavigate } from "@tanstack/react-router";
import { type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import type { ContentText as ContentTextValue, EnMarkSetting, LessonPlayerProps, LessonStep, MessageKey, StepNavItem } from "../../../../contracts/ui/components";
import {
  ApiError,
  completeActivity,
  getInterfaceText,
  getLesson,
  getPreferences,
  isNotBuiltYet,
  isNotSignedIn,
  type Lesson,
  type LessonRun,
  startLessonRun,
} from "../../api/client";
import { Button, Dialog, Link, useControlLabel } from "../../components/controls";
import { ContentText, EnglishLayerProvider, EnglishSwitch } from "../../components/en-marks";
import { Cluster } from "../../components/layout";
import { LessonPlayer, StepNav } from "../../components/lesson";
import { lookUp, type MessageCatalogue, MessagesProvider, Text } from "../../components/messages";
import { langTag } from "../../lang";
import { ActivityView, NEEDS_ANSWER } from "./activities";
import { deviceKind, flatten, type PlacedActivity, startIndex, stepElementKey, stepStates } from "./progress";
import { lessonCatalogue, pageText } from "./text";
import "./lesson-page.css";

export type LessonMode = LessonPlayerProps["mode"];

/** Why the learner's place is not being saved. not_available: the routes answer 501 because they are not built yet.
 * not_started: the run could not be started for another reason. failed: an activity could not be marked done. */
type SaveProblem = "not_available" | "not_started" | "failed" | null;

const LANGUAGE_CODE = /^[a-z]{2,3}$/;

/** Tries a request again after a lost connection, and not after an answer from the server, such as a 501. */
function retryLostConnections(failures: number, error: unknown): boolean {
  return !(error instanceof ApiError) && failures < 2;
}

function startProblemOf(error: unknown): SaveProblem {
  return isNotBuiltYet(error) ? "not_available" : "not_started";
}

const SAVE_PROBLEM_TEXT = {
  not_available: "lesson.saving_not_available",
  not_started: "lesson.saving_not_started",
  failed: "lesson.saving_failed",
} as const;

/** The text of the dialog for Stop. With a run, the activities saved before the problem are kept. */
function stopTextKey(problem: NonNullable<SaveProblem>, hasRun: boolean) {
  if (hasRun) return "lesson.stop_behind_body";
  return problem === "not_available" ? "lesson.stop_unsaved_body" : "lesson.stop_not_started_body";
}

function now(): string {
  return new Date().toISOString();
}

/** The frame of the page: the header with the English switch, and the main region. */
function PageFrame({ catalogue, enMarks, englishSwitch, children }: { catalogue: MessageCatalogue; enMarks: EnMarkSetting; englishSwitch: boolean; children: ReactNode }) {
  // The switch starts in the learner's saved state. Saving a change belongs to the settings (story E13-003).
  const [switched, setSwitched] = useState<boolean | null>(null);
  const switchName = lookUp(catalogue, { messageKey: "element.english_switch" as MessageKey });
  return (
    <MessagesProvider catalogue={catalogue}>
      <EnglishLayerProvider enMarkSetting={enMarks} showAllEnglish={switched ?? englishSwitch} onShowAllEnglishChange={setSwitched}>
        <header className="lesson-page__header">
          <EnglishSwitch name={{ tl: switchName.tl, en: switchName.en }} lang={catalogue.lang} />
        </header>
        <main className="lesson-page">{children}</main>
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}

/** The line that says whether the learner's place is saved. It is a live region that is on the page from the start,
 * so that a screen reader announces a message put into it later. */
function SaveStatus({ problem }: { problem: SaveProblem }) {
  return (
    <p role="status" className="lesson-page__status">
      {problem && <Text {...pageText(SAVE_PROBLEM_TEXT[problem])} kind="sentence" />}
    </p>
  );
}

/** The end of the lesson, until the end-of-lesson summary of story E14-003 is there. */
function LessonEnd({ title, lang, steps, onSelectStep, focusOnArrival }: { title: ContentTextValue; lang: string; steps: StepNavItem[]; onSelectStep: (step: LessonStep) => void; focusOnArrival: boolean }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const headingId = useId();
  const { label, mark } = useControlLabel({ messageKey: "element.end_of_lesson" as MessageKey });
  useEffect(() => {
    // Focus moves here after Continue on the last activity, for the reason given in LessonPlayer.
    if (focusOnArrival) heading.current?.focus();
  }, [focusOnArrival]);
  return (
    <div className="lesson-player">
      <h1 className="lesson-player__title">
        <ContentText text={title} kind="label" lang={lang} role="content" />
      </h1>
      <StepNav steps={steps} onSelect={onSelectStep} />
      <section className="panel panel--paper lesson-page__end" aria-labelledby={headingId}>
        <span className="lesson-player__step-row">
          <h2 id={headingId} ref={heading} tabIndex={-1} className="lesson-player__step">
            {label}
          </h2>
          {mark}
        </span>
        <p>
          <Text {...pageText("lesson.end_body")} kind="sentence" />
        </p>
        <Link label={pageText("lesson.back_home")} to="/" />
      </section>
    </div>
  );
}

/** The dialog for Stop when the learner's place is not saved, so that leaving loses it or part of it. */
function StopUnsavedDialog({ problem, hasRun, onClose, onStop }: { problem: SaveProblem; hasRun: boolean; onClose: () => void; onStop: () => void }) {
  return (
    <Dialog title={pageText("lesson.stop_unsaved_title")} isOpen={problem !== null} onClose={onClose} role="alertdialog">
      <p>{problem && <Text {...pageText(stopTextKey(problem, hasRun))} kind="sentence" />}</p>
      <Cluster gap="s" justify="end">
        <Button label={pageText("lesson.back_to_lesson")} variant="secondary" onPress={onClose} />
        <Button label={pageText("lesson.stop_anyway")} variant="outline" onPress={onStop} />
      </Cluster>
    </Dialog>
  );
}

/**
 * Marks the activities the learner goes on from as done in the run. An activity that is saved, or on its way, is not
 * sent again. A save that fails on a lost connection is tried twice more. An activity whose save failed is sent again
 * with the next one, and the message about it is removed when the saves have caught up. After a 501 nothing more is
 * sent, because the route is not built.
 */
function useActivitySaves(run: LessonRun | null, startProblem: SaveProblem) {
  const [problem, setProblem] = useState<SaveProblem>(startProblem);
  const saved = useRef<Set<string>>(new Set(run?.activities.filter((state) => state.done).map((state) => state.activityId)));
  const unsaved = useRef(new Set<string>());
  const sending = useRef(new Set<string>());
  const notBuilt = useRef(false);
  const markDone = useMutation({
    mutationFn: ({ runUuid, activityId }: { runUuid: string; activityId: string }) => completeActivity(runUuid, activityId, now()),
    retry: retryLostConnections,
  });

  const save = (activityId: string) => {
    if (!run || notBuilt.current) return;
    if (!saved.current.has(activityId)) unsaved.current.add(activityId);
    for (const id of unsaved.current) {
      if (sending.current.has(id)) continue;
      sending.current.add(id);
      markDone.mutateAsync({ runUuid: run.runUuid, activityId: id }).then(
        () => {
          sending.current.delete(id);
          unsaved.current.delete(id);
          saved.current.add(id);
          if (unsaved.current.size === 0) setProblem((before) => (before === "failed" ? null : before));
        },
        (error: unknown) => {
          sending.current.delete(id);
          if (isNotBuiltYet(error)) notBuilt.current = true;
          setProblem(isNotBuiltYet(error) ? "not_available" : "failed");
        },
      );
    }
  };
  return { problem, save };
}

interface LessonRunViewProps {
  lesson: Lesson;
  /** The run, or null when it could not be started. */
  run: LessonRun | null;
  /** Why the run could not be started, when it could not. */
  startProblem: SaveProblem;
  mode: LessonMode;
  lang: string;
}

/**
 * The lesson in the player. The learner's place is kept in the page, so that it is not lost when a save fails or the
 * routes that save it answer 501. When there is a run, the activities the learner goes on from are marked done in it.
 */
function LessonRunView({ lesson, run, startProblem, mode, lang }: LessonRunViewProps) {
  const navigate = useNavigate();
  const activities: PlacedActivity[] = useMemo(() => flatten(lesson), [lesson]);
  const [index, setIndex] = useState(() => startIndex(activities, run));
  const [done, setDone] = useState<ReadonlySet<string>>(() => new Set(run?.activities.filter((state) => state.done).map((state) => state.activityId)));
  const { problem: saveProblem, save } = useActivitySaves(run, startProblem);
  const [arrivedAtEnd, setArrivedAtEnd] = useState(false);
  // The problem at the moment Stop was pressed, so that the dialog stays open if a save catches up meanwhile.
  const [stopProblem, setStopProblem] = useState<SaveProblem>(null);
  const [leftTheEnd, setLeftTheEnd] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // A step chosen at the end of the lesson opens the player anew, and the step link that had focus is gone. The
    // player moves focus to the step heading on a change of activity, and not when it is first shown, so it is moved
    // here.
    if (!leftTheEnd) return;
    setLeftTheEnd(false);
    frame.current?.querySelector<HTMLElement>(".lesson-player__step")?.focus();
  }, [leftTheEnd]);
  const steps: StepNavItem[] = stepStates(activities, index, done).map(({ step, state }) => ({
    step,
    state,
    label: { messageKey: stepElementKey(step), enMark: "faded" },
  }));
  const goToStep = (step: LessonStep) => {
    const first = activities.findIndex((placed) => placed.step === step);
    if (first < 0) return;
    if (index === activities.length) setLeftTheEnd(true);
    setIndex(first);
  };
  const goHome = () => void navigate({ to: "/" });
  const stop = () => (saveProblem === null ? goHome() : setStopProblem(saveProblem));

  const current = activities[index];
  if (!current) {
    return (
      <div ref={frame}>
        <LessonEnd title={lesson.title} lang={lang} steps={steps} onSelectStep={goToStep} focusOnArrival={arrivedAtEnd} />
      </div>
    );
  }

  const goOn = () => {
    const activityId = current.activity.id;
    setDone((before) => new Set(before).add(activityId));
    save(activityId);
    if (index + 1 === activities.length) setArrivedAtEnd(true);
    setIndex(index + 1);
  };

  return (
    <div ref={frame}>
      <LessonPlayer
        title={lesson.title}
        steps={steps}
        activity={{ index: index + 1, count: activities.length }}
        mode={run?.mode ?? mode}
        onSelectStep={goToStep}
        onStop={stop}
        onContinue={goOn}
        // An activity that needs an answer is done when the answer is right or came after the answer rung. Without a
        // run, answers cannot be checked, so the learner can go on.
        canContinue={run === null || !NEEDS_ANSWER.has(current.activity.content.kind) || done.has(current.activity.id)}
      >
        <SaveStatus problem={saveProblem} />
        <ActivityView
          key={current.activity.id}
          activity={current.activity}
          lang={lang}
          runUuid={run?.runUuid ?? null}
          onDone={() => setDone((before) => new Set(before).add(current.activity.id))}
        />
      </LessonPlayer>
      {/* The contract has no way back by one activity, so the button is after the player, and comes after Continue in
          the Tab order. A learner who has answered reaches Continue first. */}
      {index > 0 && (
        <div className="lesson-page__back">
          <Button label={pageText("lesson.previous_activity")} variant="quiet" onPress={() => setIndex(index - 1)} />
        </div>
      )}
      <StopUnsavedDialog problem={stopProblem} hasRun={run !== null} onClose={() => setStopProblem(null)} onStop={goHome} />
    </div>
  );
}

/** A message page in English, for a lesson that cannot be shown. */
function MessagePage({ children }: { children: ReactNode }) {
  return (
    <main className="lesson-page">
      <h1>{pageTextEnglish("lesson.page_name")}</h1>
      {children}
    </main>
  );
}

export interface LessonPageProps {
  /** The course language from the address, such as fx. */
  language: string;
  lessonKey: string;
  /** The mode asked for in the address. The run that is started or resumed can have another mode (startLessonRun). */
  mode: LessonMode;
}

/**
 * The lesson page (story E15-001). It loads the lesson, the pack's interface text and the learner's preferences, and
 * starts a run of the lesson or picks up the unfinished one, so the learner can stop at any point and go on later.
 * The run UUID is made on this device once for the page, so a start sent twice is saved once.
 */
export function LessonPage({ language, lessonKey, mode }: LessonPageProps) {
  const validLanguage = LANGUAGE_CODE.test(language);
  const [runUuid] = useState(() => crypto.randomUUID());
  const lesson = useQuery({
    queryKey: ["lesson", language, lessonKey],
    queryFn: ({ signal }) => getLesson(language, lessonKey, signal),
    enabled: validLanguage,
    retry: retryLostConnections,
  });
  const interfaceText = useQuery({
    queryKey: ["interface-text", language],
    queryFn: ({ signal }) => getInterfaceText(language, signal),
    enabled: validLanguage,
    retry: retryLostConnections,
  });
  const preferences = useQuery({ queryKey: ["preferences"], queryFn: ({ signal }) => getPreferences(signal), retry: retryLostConnections });
  const run = useQuery({
    queryKey: ["lesson-run", runUuid],
    queryFn: () => startLessonRun(language, lessonKey, { runUuid, mode, deviceKind: deviceKind(globalThis.innerWidth), startedAt: now() }),
    enabled: lesson.isSuccess,
    // The run is started once for the page. Its state after that is kept in the page.
    retry: retryLostConnections,
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });

  if (!validLanguage || (lesson.error instanceof ApiError && [404, 422].includes(lesson.error.status))) {
    return (
      <MessagePage>
        <p>{pageTextEnglish("lesson.not_found")}</p>
        <p>
          <RouterLink to="/">{pageTextEnglish("lesson.back_home")}</RouterLink>
        </p>
      </MessagePage>
    );
  }
  if (isNotSignedIn(lesson.error)) {
    return (
      <MessagePage>
        <p>{pageTextEnglish("lesson.not_signed_in")}</p>
        <p>
          <RouterLink to="/sign-in">{pageTextEnglish("lesson.sign_in")}</RouterLink>
        </p>
      </MessagePage>
    );
  }
  if (lesson.isError) {
    return (
      <MessagePage>
        <p role="alert">{pageTextEnglish("lesson.not_loaded")}</p>
      </MessagePage>
    );
  }

  const settled = lesson.isSuccess && !interfaceText.isPending && !preferences.isPending && !run.isPending;
  if (!settled) {
    return (
      <MessagePage>
        <p role="status">{pageTextEnglish("lesson.loading")}</p>
      </MessagePage>
    );
  }

  const lang = langTag(language);
  return (
    <PageFrame catalogue={lessonCatalogue(lang, interfaceText.data)} enMarks={preferences.data?.enMarks ?? "everywhere"} englishSwitch={preferences.data?.englishSwitch ?? false}>
      <LessonRunView lesson={lesson.data} run={run.data ?? null} startProblem={run.isError ? startProblemOf(run.error) : null} mode={mode} lang={lang} />
    </PageFrame>
  );
}

/** The English of one of the page's messages, for the pages shown before the pack's interface text is loaded. */
function pageTextEnglish(key: Parameters<typeof pageText>[0]): string {
  return lookUp(lessonCatalogue("en", undefined), pageText(key)).en;
}
