import { Button, Label, ListBox, ListBoxItem, Popover, Select as AriaSelect, SelectValue, Text, useLocale } from "react-aria-components";
import type { Choice, SelectProps } from "../../../../contracts/ui/components";
import { shownText, useMessage } from "../messages";
import { BelongingText, useControlLabel } from "./useControlLabel";
import "./controls.css";

/** Text that belongs to an option, in the language of the select's label. */
function OptionText({ text, inEnglish }: { text: Choice<string>["label"]; inEnglish: boolean }) {
  return <BelongingText message={useMessage(text)} inEnglish={inEnglish} />;
}

/** One option in the list. An option cannot hold a button, so it has no EN mark; it is in English when the label is. */
function Option<Value extends string>({ option, inEnglish }: { option: Choice<Value>; inEnglish: boolean }) {
  const label = useMessage(option.label);
  return (
    <ListBoxItem className="select__option" id={option.value} textValue={shownText(label, inEnglish).text}>
      <Text slot="label">
        <BelongingText message={label} inEnglish={inEnglish} />
      </Text>
      {option.description && (
        <Text slot="description" className="select__description">
          <OptionText text={option.description} inEnglish={inEnglish} />
        </Text>
      )}
    </ListBoxItem>
  );
}

/**
 * A single choice from many options, from React Aria Components (story E13-004). The EN mark of the label is beside
 * the label. The options are shown in English while the label is. The list opens in the direction of the locale.
 * While nothing is chosen, the button is empty: React Aria's placeholder text is not from the catalogue.
 */
export function Select<Value extends string>({ label, options, value, onChange }: SelectProps<Value>) {
  const { label: text, mark, inEnglish } = useControlLabel(label);
  const { direction } = useLocale();
  return (
    <AriaSelect className="select" placeholder="" value={value} onChange={(chosen) => chosen !== null && onChange(String(chosen) as Value)}>
      <span className="field__label-row">
        <Label className="field__label">{text}</Label>
        {mark}
      </span>
      <Button className="select__button">
        <SelectValue className="select__value" />
        <span className="select__arrow" aria-hidden="true" />
      </Button>
      <Popover className="select__popover" dir={direction}>
        <ListBox className="select__list">
          {options.map((option) => (
            <Option key={option.value} option={option} inEnglish={inEnglish} />
          ))}
        </ListBox>
      </Popover>
    </AriaSelect>
  );
}
