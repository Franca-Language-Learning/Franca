import { useId } from "react";
import { Link } from "react-aria-components";
import type { Components, MessageKey, StepNavItem } from "../../../../contracts/ui/components";
import { useControlLabel } from "../controls";
import { useEnglishLayer } from "../en-marks";
import { shownText, useMessage } from "../messages";
import "./lesson.css";

const NAV_NAME = { messageKey: "lesson.steps" as MessageKey };
const DONE = { messageKey: "lesson.step_done" as MessageKey };

/** The nav landmark's name, in the course language when the pack has it. An aria-label cannot have a lang, so the
 * name is a hidden element that the nav points to. */
function NavName({ id }: { id: string }) {
  const shown = shownText(useMessage(NAV_NAME), useEnglishLayer().showAllEnglish);
  return (
    <span id={id} lang={shown.lang} hidden>
      {shown.text}
    </span>
  );
}

/** One step: a link with the step's name, and its EN mark beside it. A done step has "(done)" added to its name for
 * screen readers, in the language its name is shown in; the tick in front of it is drawn by the style sheet. */
function StepLink({ step, label, state, onSelect }: StepNavItem & { onSelect: Components["StepNav"]["onSelect"] }) {
  const { label: name, mark, inEnglish } = useControlLabel(label);
  const done = shownText(useMessage(DONE), inEnglish);
  return (
    <li className="step-nav__item" data-state={state}>
      <span className="control-unit">
        <Link className="step-nav__link" onPress={() => onSelect(step)} aria-current={state === "current" ? "step" : undefined}>
          {name}
          {state === "done" && (
            <>
              {" "}
              <span className="visually-hidden" lang={done.lang}>
                ({done.text})
              </span>
            </>
          )}
        </Link>
        {mark}
      </span>
    </li>
  );
}

/**
 * The lesson's steps with where the learner is (story E15-001): an ordered list of links in a nav landmark. The current
 * step has aria-current="step". Any step can be opened, because no step is locked.
 */
export function StepNav({ steps, onSelect }: Components["StepNav"]) {
  const nameId = useId();
  return (
    <nav className="step-nav" aria-labelledby={nameId}>
      <NavName id={nameId} />
      <ol className="step-nav__list">
        {steps.map((item) => (
          <StepLink key={item.step} {...item} onSelect={onSelect} />
        ))}
      </ol>
    </nav>
  );
}
