import { useEffect, useId, useRef } from "react";
import { ProgressBar } from "react-aria-components";
import type { Components, ControlText, MessageKey } from "../../../../contracts/ui/components";
import { Button, useControlLabel } from "../controls";
import { ContentText, useEnglishLayer } from "../en-marks";
import { Cluster } from "../layout";
import { shownText, Text, useCatalogue, useMessage } from "../messages";
import { StepNav } from "./StepNav";
import "./lesson.css";

const CONTINUE: ControlText = { messageKey: "element.continue" as MessageKey, enMark: "faded" };
const STOP: ControlText = { messageKey: "element.stop" as MessageKey, enMark: "faded" };
const PROGRESS = { messageKey: "lesson.progress" as MessageKey };
const MODE_NOTES = {
  redo: "lesson.mode_redo" as MessageKey,
  preview: "lesson.mode_preview" as MessageKey,
};

/** Text from the catalogue for an element that cannot hold an EN mark, such as the inside of a progress bar. */
function useShownMessage(text: ControlText) {
  return shownText(useMessage(text), useEnglishLayer().showAllEnglish);
}

/**
 * The progress through the activities, as a progress bar from React Aria Components with aria-valuenow and the text
 * "Activity 3 of 7" as its value text. The bar is one segment for each activity. The Content-Security-Policy allows no
 * style attributes, so a bar with a width in percent cannot be drawn, and segments with a data attribute can.
 */
function Progress({ index, count, textId }: { index: number; count: number; textId: string }) {
  const name = useShownMessage(PROGRESS);
  const nameId = useId();
  const valueText = useShownMessage({ messageKey: "lesson.activity_of" as MessageKey, values: { index, count } });
  return (
    <ProgressBar className="lesson-progress" value={index} minValue={0} maxValue={count} valueLabel={valueText.text} aria-labelledby={nameId}>
      <span id={nameId} lang={name.lang} hidden>
        {name.text}
      </span>
      <span id={textId} className="lesson-progress__text" lang={valueText.lang}>
        {valueText.text}
      </span>
      <span className="lesson-progress__bar" aria-hidden="true">
        {Array.from({ length: count }, (_, position) => (
          <span
            key={position}
            className="lesson-progress__segment"
            data-state={position + 1 < index ? "before" : position + 1 === index ? "current" : "after"}
          />
        ))}
      </span>
    </ProgressBar>
  );
}

/**
 * The heading of the current step. It takes focus when the learner moves to another activity: see LessonPlayer.
 * aria-describedby points to the progress text, so a screen reader reads "Practise, Activity 4 of 7" on arrival.
 */
function StepHeading({ id, label, describedBy, focusKey }: { id: string; label: ControlText; describedBy: string; focusKey: string }) {
  const { label: text, mark } = useControlLabel(label);
  const heading = useRef<HTMLHeadingElement>(null);
  const shownFor = useRef(focusKey);
  useEffect(() => {
    if (shownFor.current === focusKey) return;
    shownFor.current = focusKey;
    heading.current?.focus();
  }, [focusKey]);
  return (
    <span className="lesson-player__step-row">
      <h2 id={id} ref={heading} className="lesson-player__step" tabIndex={-1} aria-describedby={describedBy}>
        {text}
      </h2>
      {mark}
    </span>
  );
}

/**
 * The frame of the lesson player (story E15-001): the lesson's title with the Stop button, the step navigation, and
 * the your-turn surface with the step's name, the progress, the activity and the Continue button.
 *
 * When the activity changes, focus is moved to the step's heading, and not announced through a live region. The
 * Continue button or step link that the learner pressed belongs to the activity that has gone, so leaving focus there
 * would leave a keyboard user at the end of content they have finished. On the heading, a screen reader reads the
 * step's name and the progress, and the next Tab press goes into the new activity. Focus stays where it is when the
 * player is first shown, so that the page opens at its top as other pages do.
 */
export function LessonPlayer({ title, steps, activity, mode, onSelectStep, onStop, onContinue, canContinue, children }: Components["LessonPlayer"]) {
  const headingId = useId();
  const progressTextId = useId();
  const current = steps.find((step) => step.state === "current") ?? steps[0];
  // The props have no language, so the title has the lang of the screen's catalogue, which is the course language.
  const { lang } = useCatalogue();
  return (
    <div className="lesson-player">
      <div className="lesson-player__top">
        <h1 className="lesson-player__title">
          <ContentText text={title} kind="label" lang={lang} role="content" />
        </h1>
        <Button label={STOP} variant="outline" onPress={onStop} />
      </div>
      {mode !== "learn" && (
        <p className="lesson-player__mode">
          <Text messageKey={MODE_NOTES[mode]} kind="sentence" />
        </p>
      )}
      <StepNav steps={steps} onSelect={onSelectStep} />
      <section className="panel panel--your-turn lesson-player__activity" aria-labelledby={headingId}>
        {current && <StepHeading id={headingId} label={current.label} describedBy={progressTextId} focusKey={`${activity.index}`} />}
        <Progress index={activity.index} count={activity.count} textId={progressTextId} />
        <div className="lesson-player__content">{children}</div>
        <Cluster gap="s" justify="end">
          <Button label={CONTINUE} variant="primary" onPress={onContinue} isDisabled={!canContinue} />
        </Cluster>
      </section>
    </div>
  );
}
