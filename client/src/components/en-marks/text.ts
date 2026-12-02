import type { ControlText, MessageKey } from "../../../../contracts/ui/components";

// The English interface text of the EN marks (story E13-003), by message key. The text follows the writing rules in
// the language-standard skill, and an independent agent reviews it. When the message catalogues of story E13-011 are
// there, this list is replaced by them. Until then, a key that is not here is an error.

const ENGLISH: Readonly<Record<string, string>> = {
  // The accessible name of an EN mark. It starts with the mark's visible text, so that a learner who uses speech
  // input can say "EN" (WCAG 2.5.3).
  "en_mark.label": "EN, English for: {text}",
  // The accessible name of the EN mark of a section of a rule card (story E15-004). The heading of the section has a
  // mark of its own, with the first name.
  "en_mark.section_label": "EN, English for the text of: {name}",
};

/** The English text of a control, with each {name} in it replaced by its value. Throws for a key that is not in the list. */
export function englishText({ messageKey, values = {} }: ControlText): string {
  const template = ENGLISH[messageKey];
  if (template === undefined) throw new Error(`There is no English text for the message key ${messageKey}`);
  return template.replace(/\{(\w+)\}/g, (placeholder, name: string) => (Object.hasOwn(values, name) ? String(values[name]) : placeholder));
}

/** The label of the EN mark of a section of a rule card, by the section's name as it is shown. */
export function sectionEnMarkLabel(name: string): ControlText {
  return { messageKey: "en_mark.section_label" as MessageKey, values: { name } };
}

/** The label of the EN mark for a piece of course-language text. */
export function enMarkLabel(text: string): ControlText {
  return { messageKey: "en_mark.label" as MessageKey, values: { text } };
}
