import { type ReactNode, useState } from "react";
import type { ControlText } from "../../../../contracts/ui/components";
import { EnMark, enMarkLabel, hasEnMark, useEnglishLayer } from "../en-marks";
import { type Message, shownText, useMessage } from "../messages";

/** The label of a control, ready to be put inside the control, and its EN mark, which goes beside the control. */
export interface ControlLabel {
  /** The label in the course language, or in English while the mark is pressed or the header switch is on. */
  label: ReactNode;
  /** The EN mark, or null when the label has none. A mark is a button, so it cannot be inside another control. */
  mark: ReactNode;
  /** The text of the label as shown, for an aria-label or a textValue. */
  name: string;
  /** Whether the label is shown in English. Text that belongs to the label, such as a description, follows it. */
  inEnglish: boolean;
}

/**
 * The label of a control from its message key, with its EN mark (story E13-004). Labels of controls are interface
 * text, so the learner's setting "content_only" leaves the mark out. There is no mark when the catalogue has the label
 * in English only. The rules are the ones of ContentText (story E13-003).
 */
export function useControlLabel(text: ControlText): ControlLabel {
  const message = useMessage(text);
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  const withMark = message.tl !== null && hasEnMark(enMarkSetting, "interface");
  const inEnglish = message.tl === null || showAllEnglish || (withMark && isPressed);
  const shown = shownText(message, inEnglish);
  return {
    label: (
      <span className="control-label" lang={shown.lang}>
        {shown.text}
      </span>
    ),
    mark: withMark ? (
      <EnMark
        english={message.en}
        kind="label"
        emphasis={text.enMark ?? "normal"}
        isPressed={isPressed}
        onPressedChange={setPressed}
        label={enMarkLabel(message.tl ?? message.en)}
      />
    ) : null,
    name: shown.text,
    inEnglish,
  };
}

/** Text that belongs to a label, such as an option's description, in the same language as the label. */
export function BelongingText({ message, inEnglish }: { message: Message; inEnglish: boolean }) {
  const shown = shownText(message, inEnglish);
  return <span lang={shown.lang}>{shown.text}</span>;
}

/**
 * The name of an element that has no visible label, such as a tab list or the panel of a popover, for aria-labelledby.
 * It is hidden, and it has the lang of the language it is shown in, which an aria-label cannot have.
 */
export function HiddenName({ id, message, inEnglish }: { id: string; message: Message; inEnglish: boolean }) {
  const shown = shownText(message, inEnglish);
  return (
    <span id={id} lang={shown.lang} hidden>
      {shown.text}
    </span>
  );
}
