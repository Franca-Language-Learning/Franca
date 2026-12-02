import { type ReactNode, type RefObject, useEffect, useId, useRef } from "react";
import { RadioGroup } from "react-aria-components";
import type { Components, ControlText, HelpLadderProps, HelpRung, MessageKey } from "../../../../contracts/ui/components";
import { Button, useControlLabel } from "../controls";
import { useEnglishLayer } from "../en-marks";
import { lookUp, shownText, Text, useCatalogue } from "../messages";
import { asPrompt, EnglishFirst, HiddenText, Option, type ShownText, useShownEnglishFirst } from "./options";
import "./help-ladder.css";

/** The names of the rungs, which are interface elements with names in the pack's ui.yaml. */
const RUNG_NAMES: Readonly<Record<HelpRung, ControlText>> = {
  1: { messageKey: "element.hint" as MessageKey },
  2: { messageKey: "element.step_by_step" as MessageKey },
  3: { messageKey: "element.answer" as MessageKey },
};

const message = (key: string): ControlText => ({ messageKey: key as MessageKey });

/** One open rung: its name as a heading with its EN mark, and its content. The heading can take focus. */
function Rung({ rung, headingRef, children }: { rung: HelpRung; headingRef: RefObject<HTMLHeadingElement | null>; children: ReactNode }) {
  const { label, mark } = useControlLabel(RUNG_NAMES[rung]);
  return (
    <div className="help-ladder__rung" data-rung={rung}>
      <span className="help-ladder__heading-row">
        <h4 ref={headingRef} className="help-ladder__heading" tabIndex={-1}>
          {label}
        </h4>
        {mark}
      </span>
      {children}
    </div>
  );
}

type HelpStep = NonNullable<HelpLadderProps["steps"]>[number];

/** The text of a step's result for the chosen outcome, in the language the screen shows its interface text in. */
function useStepResult(step: HelpStep): ShownText | undefined {
  const catalogue = useCatalogue();
  const { showAllEnglish } = useEnglishLayer();
  if (step.chosenOutcomeNo === undefined) return undefined;
  const key = step.chosenOutcomeNo === step.expectedOutcomeNo ? "help.step_right" : "help.step_wrong";
  return shownText(lookUp(catalogue, message(key)), showAllEnglish);
}

/**
 * One step of the rule as a radio group of its outcomes, named by its question. The chosen outcome is described as
 * right or not right at once, from the outcome that the server gives for this exercise. After a right outcome, the
 * group is read-only.
 */
function Step({ step, lang, onChoose }: { step: HelpStep; lang: string; onChoose?: (stepKey: string, outcomeNo: number) => void }) {
  const nameId = useId();
  const name = useShownEnglishFirst(step.question, lang)!;
  const result = useStepResult(step);
  const isRight = step.chosenOutcomeNo === step.expectedOutcomeNo;
  return (
    <li className="help-ladder__step">
      <HiddenText id={nameId} text={name} />
      <p className="help-ladder__question">
        <EnglishFirst text={step.question} lang={lang} />
      </p>
      <RadioGroup
        className="choice-group"
        aria-labelledby={nameId}
        value={step.chosenOutcomeNo === undefined ? null : String(step.chosenOutcomeNo)}
        onChange={(value) => onChoose?.(step.key, Number(value))}
        isReadOnly={isRight}
      >
        {step.outcomes.map((outcome) => {
          const chosen = outcome.no === step.chosenOutcomeNo;
          return (
            <Option
              key={outcome.no}
              control="radio"
              value={String(outcome.no)}
              text={asPrompt(outcome.answer)}
              lang={lang}
              state={chosen ? (isRight ? "right" : "not-right") : undefined}
              note={chosen && result && <span lang={result.lang}>{result.text}</span>}
              description={chosen && result && <span lang={result.lang}>{result.text}</span>}
            />
          );
        })}
      </RadioGroup>
    </li>
  );
}

/**
 * The help ladder under an answer (story E07-008). There is a button for the next rung the gap has, so the rungs open
 * in order: the hint, step by step, then the answer. Each rung that is open stays shown. When a rung opens, focus moves
 * to its heading, so that a screen reader reads the new help and the next Tab press goes into it.
 *
 * The props have no language, so the course-language text has the lang of the screen's catalogue.
 */
export function HelpLadder({ rung, available, onOpen, hint, steps, onChooseOutcome, answer, onOpenRuleCard }: Components["HelpLadder"]) {
  const { lang } = useCatalogue();
  const headings = { 1: useRef<HTMLHeadingElement>(null), 2: useRef<HTMLHeadingElement>(null), 3: useRef<HTMLHeadingElement>(null) };
  const shownRung = useRef(rung);
  useEffect(() => {
    if (rung <= shownRung.current) {
      shownRung.current = rung;
      return;
    }
    shownRung.current = rung;
    if (rung !== 0) headings[rung].current?.focus();
  });
  const next = [...available].sort((a, b) => a - b).find((candidate) => candidate > rung);
  return (
    <div className="help-ladder">
      {rung >= 1 && hint && (
        <Rung rung={1} headingRef={headings[1]}>
          <p className="help-ladder__hint">
            <EnglishFirst text={hint} lang={lang} />
          </p>
        </Rung>
      )}
      {rung >= 2 && steps && (
        <Rung rung={2} headingRef={headings[2]}>
          <ol className="help-ladder__steps">
            {steps.map((step) => (
              <Step key={step.key} step={step} lang={lang} onChoose={onChooseOutcome} />
            ))}
          </ol>
        </Rung>
      )}
      {rung >= 3 && answer && (
        <Rung rung={3} headingRef={headings[3]}>
          <p className="help-ladder__answer" lang={lang}>
            {answer.text}
          </p>
          {answer.alsoAccepted.length > 0 && (
            <>
              <p className="help-ladder__also-label">
                <Text {...message("help.also_accepted")} kind="label" />
              </p>
              <ul className="help-ladder__also">
                {answer.alsoAccepted.map((text) => (
                  <li key={text} lang={lang}>
                    {text}
                  </li>
                ))}
              </ul>
            </>
          )}
          {answer.note && (
            <p className="help-ladder__note">
              <EnglishFirst text={answer.note} lang={lang} />
            </p>
          )}
          {onOpenRuleCard && <Button label={message("help.open_rule_card")} variant="quiet" onPress={onOpenRuleCard} />}
        </Rung>
      )}
      {next !== undefined && (
        <div className="help-ladder__next">
          <Button label={RUNG_NAMES[next]} variant="outline" onPress={() => onOpen(next)} />
        </div>
      )}
    </div>
  );
}
