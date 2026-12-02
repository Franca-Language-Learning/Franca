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
import { ActivityView } from "./activities";
import { deviceKind, flatten, type PlacedActivity, startIndex, stepElementKey, stepStates } from "./progress";
import { lessonCatalogue, pageText } from "./text";
import "./lesson-page.css";

export type LessonMode = LessonPlayerProps["mode"];

/** Why the learner's place is not being saved: the routes are not built yet (501), or a save failed. */
type SaveProblem = "not_available" | "failed" | null;

const LANGUAGE_CODE = /^[a-z]{2,3}$/;

/** Tries a request again after a lost connection, and not after an answer from the server, such as a 501. */
function retryLostConnections(failures: number, error: unknown): boolean {
  return !(error instanceof ApiError) && failures < 2;
}

function saveProblemOf(error: unknown): SaveProblem {
  return isNotBuiltYet(error) ? "not_available" : "failed";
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
      {problem === "not_available" && <Text {...pageText("lesson.saving_not_available")} kind="sentence" />}
      {problem === "failed" && <Text {...pageText("lesson.saving_failed")} kind="sentence" />}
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

/** The dialog for Stop when the learner's place is not saved, so that leaving loses it. */
function StopUnsavedDialog({ isOpen, onClose, onStop }: { isOpen: boolean; onClose: () => void; onStop: () => void }) {
  return (
    <Dialog title={pageText("lesson.stop_unsaved_title")} isOpen={isOpen} onClose={onClose} role="alertdialog">
      <p>
        <Text {...pageText("lesson.stop_unsaved_body")} kind="sentence" />
      </p>
      <Cluster gap="s" justify="end">
        <Button label={pageText("lesson.back_to_lesson")} variant="secondary" onPress={onClose} />
        <Button label={pageText("lesson.stop_anyway")} variant="outline" onPress={onStop} />
      </Cluster>
    </Dialog>
  );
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
 * routes that save it answer 501. When a run is saved, each activity the learner goes on from is marked done in it.
 */
function LessonRunView({ lesson, run, startProblem, mode, lang }: LessonRunViewProps) {
  const navigate = useNavigate();
  const activities: PlacedActivity[] = useMemo(() => flatten(lesson), [lesson]);
  const [index, setIndex] = useState(() => startIndex(activities, run));
  const [done, setDone] = useState<ReadonlySet<string>>(() => new Set(run?.activities.filter((state) => state.done).map((state) => state.activityId)));
  const [saveProblem, setSaveProblem] = useState<SaveProblem>(startProblem);
  const [arrivedAtEnd, setArrivedAtEnd] = useState(false);
  const [askingToStop, setAskingToStop] = useState(false);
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
  const markDone = useMutation({
    mutationFn: ({ runUuid, activityId }: { runUuid: string; activityId: string }) => completeActivity(runUuid, activityId, now()),
    onError: (error) => setSaveProblem(saveProblemOf(error)),
  });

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
  const stop = () => (run && saveProblem === null ? goHome() : setAskingToStop(true));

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
    if (run) markDone.mutate({ runUuid: run.runUuid, activityId });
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
        // The placeholders need no answer. The stories of the activities give this from the activity's state.
        canContinue
      >
        <SaveStatus problem={saveProblem} />
        <ActivityView key={current.activity.id} activity={current.activity} lang={lang} />
        {index > 0 && <Button label={pageText("lesson.previous_activity")} variant="quiet" onPress={() => setIndex(index - 1)} />}
      </LessonPlayer>
      <StopUnsavedDialog isOpen={askingToStop} onClose={() => setAskingToStop(false)} onStop={goHome} />
    </div>
  );
}

/** A message page in English, for a lesson that cannot be shown. */
function MessagePage({ children }: { children: ReactNode }) {
  return (
    <main className="lesson-page">
      <h1>Lesson</h1>
      {children}
    </main>
  );
}

export interface LessonPageProps {
  /** The course language from the address, such as fx. */
  language: string;
  lessonKey: string;
  /** The mode asked for in the address. An unfinished run is resumed in its own mode. */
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
    // The start waits for the other requests. A browser that has no anti-forgery cookie yet gets a new one with each
    // answer, so a start sent while other answers are on their way can have a token that has just been replaced.
    enabled: lesson.isSuccess && !interfaceText.isPending && !preferences.isPending,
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
        <p>
          You are not signed in. <RouterLink to="/sign-in">Sign in</RouterLink>, then open this lesson again.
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
      <LessonRunView lesson={lesson.data} run={run.data ?? null} startProblem={run.isError ? saveProblemOf(run.error) : null} mode={mode} lang={lang} />
    </PageFrame>
  );
}

/** The English of one of the page's messages, for the pages shown before the pack's interface text is loaded. */
function pageTextEnglish(key: Parameters<typeof pageText>[0]): string {
  return lookUp(lessonCatalogue("en", undefined), pageText(key)).en;
}
