import { Fragment, type ReactNode, useEffect, useId, useRef } from "react";
import { Button as AriaButton } from "react-aria-components";
import type { Components, ControlText, HelpLadderProps, HelpRung, MessageKey } from "../../../../contracts/ui/components";
import { Button, useControlLabel } from "../controls";
import { Cluster } from "../layout";
import { Text, useCatalogue } from "../messages";
import { EnglishFirst, useShownEnglishFirst } from "./EnglishFirst";
import "./answers.css";

/** The name of each rung, from the interface element keys of the pack. */
const RUNG_NAMES: Readonly<Record<HelpRung, ControlText>> = {
  1: { messageKey: "element.hint" as MessageKey },
  2: { messageKey: "element.step_by_step" as MessageKey },
  3: { messageKey: "element.answer" as MessageKey },
};

const message = (key: string, values?: ControlText["values"]): ControlText => ({ messageKey: key as MessageKey, values });

/** The rung that the learner can open next: the lowest rung the gap has above the open one, or undefined. */
export function nextRung(rung: HelpLadderProps["rung"], available: readonly HelpRung[]): HelpRung | undefined {
  return [...available].sort((first, second) => first - second).find((candidate) => candidate > rung);
}

interface RungProps {
  rung: HelpRung;
  /** Whether the heading takes focus when the rung is shown, which is when the learner opens it. */
  focusOnArrival: boolean;
  /** What a screen reader reads after the heading's name when the heading takes focus, as text with its lang. */
  description: ReactNode;
  children: ReactNode;
}

/**
 * One open rung: its name as a heading, then what it says. When the learner opens the rung, focus moves to the heading,
 * so a screen reader reads the rung's name and what it says, and the next Tab press goes into the rung. The button
 * that opened the rung is then named after the next rung, or is gone after the last one.
 */
function Rung({ rung, focusOnArrival, description, children }: RungProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const descriptionId = useId();
  const { label, mark } = useControlLabel(RUNG_NAMES[rung]);
  // focusOnArrival does not change while the rung is shown, so focus moves once, when the rung is first shown.
  useEffect(() => {
    if (focusOnArrival) heading.current?.focus();
  }, [focusOnArrival]);
  return (
    <div className="help-ladder__rung" data-rung={rung}>
      <span className="help-ladder__heading-row">
        <h4 ref={heading} className="help-ladder__heading" tabIndex={-1} aria-describedby={descriptionId}>
          {label}
        </h4>
        {mark}
      </span>
      <div id={descriptionId} hidden>
        {description}
      </div>
      {children}
    </div>
  );
}

type Step = NonNullable<HelpLadderProps["steps"]>[number];
type Outcome = Step["outcomes"][number];

/** An outcome of a rule step as a button. A button cannot hold an EN mark, so the outcome is in English while the header switch is on. */
function OutcomeButton({ outcome, onPress }: { outcome: Outcome; onPress: () => void }) {
  const shown = useShownEnglishFirst(outcome.answer);
  return (
    <AriaButton className="button button--outline" onPress={onPress}>
      <span className="control-label" lang={shown.lang}>
        {shown.text}
      </span>
    </AriaButton>
  );
}

/** An outcome as text, in the result of a step. */
function OutcomeText({ outcome }: { outcome: Outcome | undefined }) {
  return outcome ? <EnglishFirst text={outcome.answer} /> : null;
}

/**
 * The result of a step the learner has answered. A right choice has an ink tick and the verdict word. A wrong choice is
 * a hint strip with the learner's choice and the right one, as the design language has no error colour. When the
 * learner has just chosen, the result takes focus, because the buttons of the outcomes are gone.
 */
function StepResult({ step, focusOnArrival }: { step: Step; focusOnArrival: boolean }) {
  const element = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (focusOnArrival) element.current?.focus();
  }, [focusOnArrival]);
  const outcome = (no: number | undefined) => step.outcomes.find((candidate) => candidate.no === no);
  if (step.chosenOutcomeNo === step.expectedOutcomeNo) {
    return (
      <div ref={element} tabIndex={-1} className="verdict verdict--correct">
        <Text {...message("help.step_right")} kind="label" />
      </div>
    );
  }
  return (
    <div ref={element} tabIndex={-1} className="hint-strip">
      <dl className="answer-terms">
        <dt>
          <Text {...message("help.your_choice")} kind="label" />
        </dt>
        <dd>
          <OutcomeText outcome={outcome(step.chosenOutcomeNo)} />
        </dd>
        <dt>
          <Text {...message("help.right_choice")} kind="label" />
        </dt>
        <dd>
          <OutcomeText outcome={outcome(step.expectedOutcomeNo)} />
        </dd>
      </dl>
    </div>
  );
}

/** The index of the step the learner is on: the first one without a choice, or the last one when all have one. */
function currentStep(steps: readonly Step[]): number {
  const first = steps.findIndex((step) => step.chosenOutcomeNo === undefined);
  return first === -1 ? steps.length - 1 : first;
}

/** The steps of the rule, one at a time: the answered steps with their results, then the step the learner is on. */
function Steps({ steps, onChooseOutcome }: { steps: readonly Step[]; onChooseOutcome?: HelpLadderProps["onChooseOutcome"] }) {
  // The steps answered before the ladder was shown, whose results do not take focus.
  const answeredAtFirst = useRef(new Set(steps.filter((step) => step.chosenOutcomeNo !== undefined).map((step) => step.key)));
  const shown = steps.slice(0, currentStep(steps) + 1);
  return (
    <ol className="help-steps">
      {shown.map((step, index) => (
        <li key={step.key} className="help-steps__step">
          <span className="help-steps__number">
            <Text {...message("help.step_of", { number: index + 1, count: steps.length })} kind="label" enMark="faded" />
          </span>
          <span className="help-steps__question">
            <EnglishFirst text={step.question} />
          </span>
          {step.chosenOutcomeNo === undefined ? (
            <Cluster gap="xs">
              {step.outcomes.map((outcome) => (
                <OutcomeButton key={outcome.no} outcome={outcome} onPress={() => onChooseOutcome?.(step.key, outcome.no)} />
              ))}
            </Cluster>
          ) : (
            <StepResult step={step} focusOnArrival={!answeredAtFirst.current.has(step.key)} />
          )}
        </li>
      ))}
    </ol>
  );
}

/** The number and the question of the step the learner is on, for the description of the rung's heading. */
function StepsDescription({ steps }: { steps: readonly Step[] }) {
  const index = currentStep(steps);
  const { lang } = useCatalogue();
  const question = useShownEnglishFirst(steps[index]?.question ?? { en: "" });
  const number = useControlLabel(message("help.step_of", { number: index + 1, count: steps.length }));
  return (
    <>
      <span lang={number.inEnglish ? "en" : lang}>{number.name}.</span> <span lang={question.lang}>{question.text}</span>
    </>
  );
}

function StepsRung({ steps, focusOnArrival, onChooseOutcome }: { steps: readonly Step[]; focusOnArrival: boolean; onChooseOutcome?: HelpLadderProps["onChooseOutcome"] }) {
  return (
    <Rung rung={2} focusOnArrival={focusOnArrival} description={<StepsDescription steps={steps} />}>
      <Steps steps={steps} onChooseOutcome={onChooseOutcome} />
    </Rung>
  );
}

function HintRung({ hint, focusOnArrival }: { hint: NonNullable<HelpLadderProps["hint"]>; focusOnArrival: boolean }) {
  const description = useShownEnglishFirst(hint);
  return (
    <Rung rung={1} focusOnArrival={focusOnArrival} description={<span lang={description.lang}>{description.text}</span>}>
      <div className="hint-strip">
        <EnglishFirst text={hint} />
      </div>
    </Rung>
  );
}

/**
 * The answer rung. The server gives the right options of a choice with several answers as one answer with a line break
 * between them, so each line is shown on a line of its own.
 */
function AnswerRung({ answer, focusOnArrival, onOpenRuleCard }: { answer: NonNullable<HelpLadderProps["answer"]>; focusOnArrival: boolean; onOpenRuleCard?: () => void }) {
  const { lang } = useCatalogue();
  const lines = answer.text.split("\n");
  return (
    <Rung rung={3} focusOnArrival={focusOnArrival} description={<span lang={lang}>{lines.join(" ")}</span>}>
      <p className="help-ladder__answer">
        {lines.map((line, index) => (
          <Fragment key={index}>
            {index > 0 && <br />}
            <span lang={lang}>{line}</span>
          </Fragment>
        ))}
      </p>
      {answer.alsoAccepted.length > 0 && (
        <dl className="answer-terms">
          <dt>
            <Text {...message("help.also_accepted")} kind="label" />
          </dt>
          <dd>
            {answer.alsoAccepted.map((other, index) => (
              <span key={other}>
                {index > 0 && ", "}
                <span lang={lang}>{other}</span>
              </span>
            ))}
          </dd>
        </dl>
      )}
      {answer.note && (
        <p className="help-ladder__note">
          <EnglishFirst text={answer.note} />
        </p>
      )}
      {onOpenRuleCard && <Button label={message("help.open_rule_card")} variant="quiet" onPress={onOpenRuleCard} />}
    </Rung>
  );
}

/**
 * The help ladder under an answer (story E07-008): a hint that names the step to think about, then the steps of the
 * rule one at a time, then the answer. The rungs open in order, and each open rung stays shown. There is one button,
 * named after the rung it opens. A rung that the gap does not have is passed over.
 */
export function HelpLadder({ rung, available, onOpen, hint, steps, onChooseOutcome, answer, onOpenRuleCard }: Components["HelpLadder"]) {
  // The rungs open when the ladder is first shown are not focused. The rungs the learner opens later are.
  const openAtFirst = useRef(rung);
  const arrives = (shown: HelpRung) => shown > openAtFirst.current;
  const next = nextRung(rung, available);
  return (
    <div className="help-ladder">
      {rung >= 1 && hint && <HintRung hint={hint} focusOnArrival={arrives(1)} />}
      {rung >= 2 && steps && steps.length > 0 && <StepsRung steps={steps} focusOnArrival={arrives(2)} onChooseOutcome={onChooseOutcome} />}
      {rung >= 3 && answer && <AnswerRung answer={answer} focusOnArrival={arrives(3)} onOpenRuleCard={onOpenRuleCard} />}
      {next !== undefined && (
        <div>
          <Button label={RUNG_NAMES[next]} variant="outline" onPress={() => onOpen(next)} />
        </div>
      )}
    </div>
  );
}
