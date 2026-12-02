// Pieces shared by the choice activity (story E15-006) and the help ladder (story E07-008): an option of a radio or
// checkbox group whose text comes from the pack, and text that the pack gives in English with the course language
// where it has it.
import { type ReactNode, useId, useState } from "react";
import { Checkbox, Radio } from "react-aria-components";
import type { EnglishFirstText, PromptText } from "../../../../contracts/ui/components";
import { ContentText, EnMark, enMarkLabel, hasEnMark, useEnglishLayer } from "../en-marks";

/** Text as it is shown, with its lang attribute. */
export interface ShownText {
  text: string;
  lang: string;
}

/**
 * The label of an option from the pack, and its EN mark. The label is in the course language, or in English while the
 * mark is pressed or the header switch is on. An option that the pack has in English only is shown in English, with no
 * mark. The option is lesson content, so the learner's setting "content_only" keeps the mark.
 */
function useOptionLabel(text: PromptText, lang: string): { shown: ShownText; mark: ReactNode } {
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  if (text.tl === null) return { shown: { text: text.en ?? "", lang: "en" }, mark: null };
  const english = text.en ? text.en : null;
  const withMark = english !== null && hasEnMark(enMarkSetting, "content");
  const inEnglish = english !== null && (showAllEnglish || (withMark && isPressed));
  return {
    shown: inEnglish ? { text: english, lang: "en" } : { text: text.tl, lang },
    mark: withMark && (
      <EnMark english={english} kind="label" isPressed={isPressed} onPressedChange={setPressed} label={enMarkLabel(text.tl)} />
    ),
  };
}

export interface OptionProps {
  control: "radio" | "checkbox";
  /** The value of the option in its group. */
  value: string;
  text: PromptText;
  /** The lang attribute of the course language. */
  lang: string;
  /** What is shown under the option after a check, such as the result and the feedback. */
  note?: ReactNode;
  /** The note in plain text, in spans with their lang attributes, for the option's accessible description. */
  description?: ReactNode;
  /** A name for the option's state, for styling, such as "right" or "not-right". */
  state?: string;
}

/**
 * One option of a radio or checkbox group from React Aria Components. The EN mark is a button, so it is beside the
 * control and not in its label. The note is under the option, and the option is described by a hidden copy of it in
 * plain text, so that a screen reader reads the result with the option and leaves out the names of the marks.
 */
export function Option({ control, value, text, lang, note, description, state }: OptionProps) {
  const { shown, mark } = useOptionLabel(text, lang);
  const descriptionId = useId();
  const Control = control === "radio" ? Radio : Checkbox;
  return (
    <span className="choice option" data-state={state}>
      <Control className="choice__control" value={value} aria-describedby={description ? descriptionId : undefined}>
        <span className={`choice__indicator choice__indicator--${control}`} aria-hidden="true" />
        <span className="choice__text option__text" lang={shown.lang}>
          {shown.text}
        </span>
      </Control>
      {mark}
      {note && <span className="option__note">{note}</span>}
      {description && (
        <span id={descriptionId} hidden>
          {description}
        </span>
      )}
    </span>
  );
}

/** Text that the pack gives in English, as a PromptText. */
export function asPrompt(text: EnglishFirstText): PromptText {
  return { tl: text.tl ?? null, en: text.en };
}

/** The text of an English-first text as it is shown: in the course language where the pack has it and the header
 * switch is off, and in English otherwise. */
export function useShownEnglishFirst(text: EnglishFirstText | undefined, lang: string): ShownText | null {
  const { showAllEnglish } = useEnglishLayer();
  if (!text) return null;
  return text.tl && !showAllEnglish ? { text: text.tl, lang } : { text: text.en, lang: "en" };
}

/** An English-first text: in the course language with its EN mark where the pack has it, and in English otherwise. */
export function EnglishFirst({ text, lang }: { text: EnglishFirstText; lang: string }) {
  if (text.tl) return <ContentText text={{ tl: text.tl, en: text.en }} kind="sentence" lang={lang} role="content" />;
  return <span lang="en">{text.en}</span>;
}

/** A name for an element that has no visible label of its own, for aria-labelledby. A hidden element can have a lang
 * attribute, which an aria-label cannot have. */
export function HiddenText({ id, text }: { id: string; text: ShownText }) {
  return (
    <span id={id} lang={text.lang} hidden>
      {text.text}
    </span>
  );
}
