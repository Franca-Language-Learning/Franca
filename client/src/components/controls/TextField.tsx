import { FieldError, Input, Label, TextField as AriaTextField, Text } from "react-aria-components";
import type { Components, ControlText } from "../../../../contracts/ui/components";
import { useCatalogue } from "../messages";
import { useControlLabel } from "./useControlLabel";
import "./controls.css";

/** The attributes of an answer field: the course language, with no spell check, autocorrect or autocapitalise. The gaps
 * of a typed answer (src/components/answers/) have them as well. */
export function answerAttributes(lang: string) {
  return { lang, spellCheck: "false", autoCorrect: "off", autoCapitalize: "off", autoComplete: "off" } as const;
}

/** The description or the error message of a field, with its EN mark after it, outside the text that describes the field. */
function FieldNote({ text, kind }: { text: ControlText; kind: "description" | "error" }) {
  const { label, mark } = useControlLabel(text);
  return (
    <span className={`field__note field__note--${kind}`}>
      {kind === "description" ? <Text slot="description">{label}</Text> : <FieldError>{label}</FieldError>}
      {mark}
    </span>
  );
}

/**
 * A text field from React Aria Components (story E13-004). The EN mark of the label is beside the label and outside
 * it, so that pressing the mark does not move focus into the field. An error message is a hint strip with an ochre
 * edge, as the design language has no error colour. The browser's own validation messages are not used.
 */
export function TextField({ label, description, errorMessage, value, onChange, purpose, isRequired, isDisabled }: Components["TextField"]) {
  const { label: text, mark } = useControlLabel(label);
  const { lang } = useCatalogue();
  return (
    <AriaTextField
      className="field"
      value={value}
      onChange={onChange}
      isRequired={isRequired}
      isDisabled={isDisabled}
      isInvalid={errorMessage !== undefined}
      validationBehavior="aria"
    >
      <span className="field__label-row">
        <Label className="field__label">{text}</Label>
        {mark}
      </span>
      <Input className="field__input" {...(purpose === "answer" && answerAttributes(lang))} />
      {description && <FieldNote text={description} kind="description" />}
      {errorMessage && <FieldNote text={errorMessage} kind="error" />}
    </AriaTextField>
  );
}
