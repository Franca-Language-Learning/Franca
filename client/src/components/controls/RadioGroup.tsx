import { useId } from "react";
import { Label, Radio, RadioGroup as AriaRadioGroup } from "react-aria-components";
import type { Choice, RadioGroupProps } from "../../../../contracts/ui/components";
import { useMessage } from "../messages";
import { BelongingText, useControlLabel } from "./useControlLabel";
import "./controls.css";

/** The description of an option, in the language of the option's label. */
function Description({ id, text, inEnglish }: { id: string; text: NonNullable<Choice<string>["description"]>; inEnglish: boolean }) {
  return (
    <span id={id} className="choice__description">
      <BelongingText message={useMessage(text)} inEnglish={inEnglish} />
    </span>
  );
}

/**
 * One option: a radio button with its label, the label's EN mark beside it, and the description under them. The
 * description is outside the radio button's label, so that it describes the option and is not part of its name.
 */
function Option<Value extends string>({ option }: { option: Choice<Value> }) {
  const { label, mark, inEnglish } = useControlLabel(option.label);
  const descriptionId = useId();
  return (
    <span className="choice">
      <Radio className="choice__control" value={option.value} aria-describedby={option.description && descriptionId}>
        <span className="choice__indicator choice__indicator--radio" aria-hidden="true" />
        <span className="choice__text">{label}</span>
      </Radio>
      {mark}
      {option.description && <Description id={descriptionId} text={option.description} inEnglish={inEnglish} />}
    </span>
  );
}

/**
 * A single choice from a few options, from React Aria Components (story E13-004), such as the depth of a rule card.
 * The learner moves the choice with the arrow keys. Each option has its EN mark beside it, and pressing the mark shows
 * the option's label and description in English.
 */
export function RadioGroup<Value extends string>({ label, options, value, onChange }: RadioGroupProps<Value>) {
  const { label: text, mark } = useControlLabel(label);
  return (
    <AriaRadioGroup className="choice-group" value={value} onChange={(chosen) => onChange(chosen as Value)}>
      <span className="field__label-row">
        <Label className="field__label">{text}</Label>
        {mark}
      </span>
      {options.map((option) => (
        <Option key={option.value} option={option} />
      ))}
    </AriaRadioGroup>
  );
}
