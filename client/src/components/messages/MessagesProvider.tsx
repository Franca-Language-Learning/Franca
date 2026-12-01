import { createContext, type ReactNode, useContext } from "react";
import type { ControlText } from "../../../../contracts/ui/components";
import { LIBRARY_ENGLISH } from "./english";

/**
 * The interface text of a screen, by message key, in the course language and in English. A screen gets it from the
 * pack's interface text (getInterfaceText in the API) and the English catalogue. Story E13-011 brings the catalogues
 * and ICU MessageFormat. Until then, a value is filled in where the message has its name in braces, such as {name}.
 */
export interface MessageCatalogue {
  /** The lang attribute of the course language, from langTag (src/lang.ts). */
  lang: string;
  /** Messages in the course language. A key that is not here is shown in English, with no EN mark. */
  courseLanguage: Readonly<Record<string, string>>;
  /** Messages in English. A key that is not here, or in the library's own English, is an error. */
  english: Readonly<Record<string, string>>;
}

/** A message in the course language (null when the catalogue has none) and in English, with the course language's lang. */
export interface Message {
  tl: string | null;
  en: string;
  lang: string;
}

const OUTSIDE_A_PROVIDER: MessageCatalogue = { lang: "en", courseLanguage: {}, english: {} };

const MessagesContext = createContext<MessageCatalogue>(OUTSIDE_A_PROVIDER);

/** The provider of the interface text for the components inside it. */
export function MessagesProvider({ catalogue, children }: { catalogue: MessageCatalogue; children: ReactNode }) {
  return <MessagesContext value={catalogue}>{children}</MessagesContext>;
}

/** The catalogue of the nearest provider. Outside a provider, there is English only, from the library's own text. */
export function useCatalogue(): MessageCatalogue {
  return useContext(MessagesContext);
}

function fillIn(template: string, values: ControlText["values"] = {}): string {
  return template.replace(/\{(\w+)\}/g, (placeholder, name: string) => (Object.hasOwn(values, name) ? String(values[name]) : placeholder));
}

/** Looks up a message in a catalogue. Throws for a key that has no English, so that a missing message is found in the tests. */
export function lookUp(catalogue: MessageCatalogue, { messageKey, values }: Pick<ControlText, "messageKey" | "values">): Message {
  const english = Object.hasOwn(catalogue.english, messageKey) ? catalogue.english[messageKey] : LIBRARY_ENGLISH[messageKey];
  if (english === undefined) throw new Error(`There is no English text for the message key ${messageKey}`);
  const courseLanguage = Object.hasOwn(catalogue.courseLanguage, messageKey) ? catalogue.courseLanguage[messageKey] : undefined;
  return { tl: courseLanguage === undefined ? null : fillIn(courseLanguage, values), en: fillIn(english, values), lang: catalogue.lang };
}

/** A message from the catalogue of the nearest provider. */
export function useMessage(text: Pick<ControlText, "messageKey" | "values">): Message {
  return lookUp(useCatalogue(), text);
}

/** The text of a message that is shown, and its lang: the English when inEnglish is true or there is no course-language text. */
export function shownText({ tl, en, lang }: Message, inEnglish: boolean): { text: string; lang: string } {
  return inEnglish || tl === null ? { text: en, lang: "en" } : { text: tl, lang };
}
