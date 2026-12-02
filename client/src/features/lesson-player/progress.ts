// Where the learner is in a lesson (story E15-001): the activities in order, the activity the player opens at, and the
// state of each step for the step navigation. These are plain functions of the lesson and the run, so they are tested
// apart from the screen.
import type { LessonStep, MessageKey } from "../../../../contracts/ui/components";
import type { Lesson, LessonActivity, LessonRun, LessonRunStart } from "../../api/client";

/** An activity with the step it belongs to. */
export interface PlacedActivity {
  step: LessonStep;
  activity: LessonActivity;
}

/** A step of the lesson, its state in the step navigation, and the place of its first activity. */
export interface StepState {
  step: LessonStep;
  state: "done" | "current" | "to-do";
  firstIndex: number;
}

/** The activities of the lesson in the order they are done: step by step, in the order of the lesson file. */
export function flatten(lesson: Lesson): PlacedActivity[] {
  return lesson.steps.flatMap(({ step, activities }) => activities.map((activity) => ({ step, activity })));
}

/**
 * The place, from 0, where the player opens. That is the run's current activity when a run is resumed, or the end of
 * the lesson (the number of activities) when the run has all of them done. A new run, no run, or a current activity
 * that is not in the lesson opens at the first activity.
 */
export function startIndex(activities: readonly PlacedActivity[], run: LessonRun | null): number {
  if (!run) return 0;
  if (run.currentActivityId === null) {
    const done = new Set(run.activities.filter((state) => state.done).map((state) => state.activityId));
    const allDone = activities.length > 0 && activities.every(({ activity }) => done.has(activity.id));
    return allDone ? activities.length : 0;
  }
  return Math.max(0, activities.findIndex(({ activity }) => activity.id === run.currentActivityId));
}

/**
 * The steps of the lesson in order. The step of the activity at `index` is current, a step with all its activities
 * done is done, and the others are to do. At the end of the lesson (`index` past the last activity) no step is current.
 */
export function stepStates(activities: readonly PlacedActivity[], index: number, done: ReadonlySet<string>): StepState[] {
  const currentStep = activities[index]?.step;
  const steps: StepState[] = [];
  activities.forEach(({ step }, position) => {
    if (steps.some((entry) => entry.step === step)) return;
    const allDone = activities.filter((entry) => entry.step === step).every(({ activity }) => done.has(activity.id));
    steps.push({ step, state: step === currentStep ? "current" : allDone ? "done" : "to-do", firstIndex: position });
  });
  return steps;
}

/** The message key of a step's name: the pack's element name step_warm_up to step_wrap_up (catalogue_ui_element). */
export function stepElementKey(step: LessonStep): MessageKey {
  return `element.step_${step.replaceAll("-", "_")}` as MessageKey;
}

/** The kind of device for a run, from the width of the window in CSS pixels. */
export function deviceKind(width: number): LessonRunStart["deviceKind"] {
  if (width < 600) return "phone";
  if (width < 1024) return "tablet";
  return "desktop";
}
