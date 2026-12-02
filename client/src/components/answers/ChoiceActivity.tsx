import { Fragment, useEffect, useId, useRef } from "react";
import { CheckboxGroup, RadioGroup } from "react-aria-components";
import type { ChoiceActivityOption, Components, ControlText, MessageKey } from "../../../../contracts/ui/components";
import { Button, useControlLabel } from "../controls";
import { ContentText, useEnglishLayer } from "../en-marks";
import { lookUp, shownText, Text, useCatalogue } from "../messages";
import { HiddenText, Option, type ShownText } from "./ChoiceOption";
import { EnglishFirst, useShownEnglishFirst } from "./EnglishFirst";
import { HelpLadder } from "./HelpLadder";
import "./answers.css";
import "./choice-activity.css";

const message = (key: string): ControlText => ({ messageKey: key as MessageKey });
const CHECK = message("element.check");

type Verdict = "correct" | "wrong" | "answer_shown";

const VERDICT_TEXT: Readonly<Record<Verdict, ControlText>> = {
  correct: message("choice.correct"),
  wrong: message("choice.wrong"),
  answer_shown: message("choice.answer_shown"),
};

/** A message in the language the screen shows its interface text in, for a hidden name or description. */
function useShownMessage(key: string): ShownText {
  return shownText(lookUp(useCatalogue(), message(key)), useEnglishLayer().showAllEnglish);
}

/** The look of the verdict line, from answers.css: a right answer has an ink tick, and a wrong one is a hint strip. */
const VERDICT_CLASS: Readonly<Record<Verdict, string>> = {
  correct: "verdict verdict--correct",
  wrong: "hint-strip",
  answer_shown: "hint-strip",
};

/**
 * The verdict line. The text is in a live region that is on the page from the start, so that a screen reader
 * announces the verdict when it is put in. The EN mark is a button, so it is beside the live region and not in it.
 */
function VerdictLine({ verdict }: { verdict: Verdict | null }) {
  // The hook needs a key when there is no verdict as well. Nothing is shown then.
  const { label, mark } = useControlLabel(VERDICT_TEXT[verdict ?? "correct"]);
  return (
    <p className={verdict ? `choice-activity__verdict ${VERDICT_CLASS[verdict]}` : "choice-activity__verdict"} data-verdict={verdict ?? undefined}>
      <span role="status">{verdict && label}</span>
      {verdict && mark}
    </p>
  );
}

/** The result of an option after a check, shown under it, and the same text for its accessible description. */
function useOptionResult(option: ChoiceActivityOption, isSelected: boolean) {
  const right = useShownMessage("choice.option_right");
  const notRight = useShownMessage("choice.option_not_right");
  const shownFeedback = useShownEnglishFirst(option.result?.feedback ?? { en: "" });
  const feedback = option.result?.feedback ? shownFeedback : null;
  if (!option.result) return {};
  const word = option.result.correct ? right : isSelected ? notRight : null;
  if (!word && !feedback) return {};
  const parts = [word, feedback].filter((part): part is ShownText => part !== null);
  // The result word and the feedback as sentences, with a space between them outside their spans.
  const description = parts.map((part, index) => (
    <Fragment key={index}>
      {index > 0 && " "}
      <span lang={part.lang}>{index < parts.length - 1 ? `${part.text}.` : part.text}</span>
    </Fragment>
  ));
  return {
    state: option.result.correct ? "right" : isSelected ? "not-right" : undefined,
    description,
    note: (
      <>
        {word && (
          <span className="option__result" lang={word.lang}>
            {option.result.correct && <span aria-hidden="true">✓ </span>}
            {word.text}
          </span>
        )}
        {option.result.feedback && (
          <span className="option__feedback">
            <EnglishFirst text={option.result.feedback} />
          </span>
        )}
      </>
    ),
  };
}

function ResultOption({ option, multiple, isSelected, lang }: { option: ChoiceActivityOption; multiple: boolean; isSelected: boolean; lang: string }) {
  const { state, description, note } = useOptionResult(option, isSelected);
  return (
    <Option
      control={multiple ? "checkbox" : "radio"}
      value={String(option.no)}
      text={option.text}
      lang={lang}
      state={state}
      note={note}
      description={description}
    />
  );
}

/** The name of the group: the instruction, in the language it is shown in, or a line of its own when there is none. */
function useGroupName(prompt: Components["ChoiceActivity"]["prompt"], lang: string): ShownText {
  const { showAllEnglish } = useEnglishLayer();
  const fallback = useShownMessage("choice.options");
  if (prompt?.tl && !(showAllEnglish && prompt.en)) return { text: prompt.tl, lang };
  if (prompt?.en) return { text: prompt.en, lang: "en" };
  return fallback;
}

/**
 * Choice, true or false, and structured input (story E15-006). One answer is a radio group and several are a
 * checkbox group, from React Aria Components, named by the instruction. The learner moves between the options of a
 * radio group with the arrow keys, and presses Check. The verdict and each option's result come from the server, and
 * are shown at once.
 *
 * The activity is finished when the answer is right, or when it was checked after the answer rung was opened (the
 * server then gives the result of each option). The group is then read-only, the Check button goes, and focus moves
 * to the chosen option, which is described by its result. When a rung is opened after a wrong answer, the screen
 * passes a null verdict, because the next answer is checked with the new rung.
 */
export function ChoiceActivity({ prompt, options, multiple, lang, selected, onChange, onCheck, verdict, ladder }: Components["ChoiceActivity"]) {
  const nameId = useId();
  const severalId = useId();
  const groupRef = useRef<HTMLDivElement>(null);
  const name = useGroupName(prompt, lang);
  const several = useShownMessage("choice.several");
  const finished = verdict === "correct" || (verdict === "wrong" && ladder.rung === 3);
  const wasFinished = useRef(finished);
  useEffect(() => {
    if (finished && !wasFinished.current) {
      const inputs = [...(groupRef.current?.querySelectorAll<HTMLInputElement>("input") ?? [])];
      (inputs.find((input) => input.checked) ?? inputs[0])?.focus();
    }
    wasFinished.current = finished;
  }, [finished]);

  const isSelected = (no: number) => selected.includes(no);
  const items = options.map((option) => <ResultOption key={option.no} option={option} multiple={multiple} isSelected={isSelected(option.no)} lang={lang} />);
  const shownVerdict: Verdict | null = verdict === "wrong" && finished ? "answer_shown" : verdict;
  return (
    <div className="choice-activity">
      <HiddenText id={nameId} text={name} />
      {prompt && (prompt.tl !== null || prompt.en !== null) && (
        <p className="choice-activity__prompt">
          {prompt.tl !== null ? (
            <ContentText text={{ tl: prompt.tl, ...(prompt.en !== null && { en: prompt.en }) }} kind="sentence" lang={lang} role="content" />
          ) : (
            <span lang="en">{prompt.en}</span>
          )}
        </p>
      )}
      {multiple ? (
        <>
          <p className="choice-activity__several">
            <Text {...message("choice.several")} kind="sentence" />
          </p>
          <HiddenText id={severalId} text={several} />
          <CheckboxGroup
            ref={groupRef}
            className="choice-group choice-activity__options"
            aria-labelledby={nameId}
            aria-describedby={severalId}
            value={selected.map(String)}
            onChange={(values) => onChange(values.map(Number).sort((a, b) => a - b))}
            isReadOnly={finished}
          >
            {items}
          </CheckboxGroup>
        </>
      ) : (
        <RadioGroup
          ref={groupRef}
          className="choice-group choice-activity__options"
          aria-labelledby={nameId}
          value={selected.length > 0 ? String(selected[0]) : null}
          onChange={(value) => onChange([Number(value)])}
          isReadOnly={finished}
        >
          {items}
        </RadioGroup>
      )}
      <VerdictLine verdict={shownVerdict} />
      {!finished && (
        <div className="choice-activity__check">
          <Button label={CHECK} variant="secondary" onPress={onCheck} isDisabled={selected.length === 0} />
        </div>
      )}
      <HelpLadder {...ladder} />
    </div>
  );
}
