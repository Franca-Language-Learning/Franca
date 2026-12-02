// Text for the stories of the choice activity and the help ladder (stories E15-006 and E07-008). The Dutch and Persian
// text was written for these stories and is not taken from a course source (decision record 0007). The interface text
// is added to the catalogue of the story's language, so that languages.ts stays as it is.
import type { ReactNode } from "react";
import { LIBRARY_ENGLISH } from "../messages/english";
import { MessagesProvider, useCatalogue } from "../messages";
import { stretch } from "./languages";

const KEYS = [
  "element.check",
  "element.hint",
  "element.step_by_step",
  "element.answer",
  "choice.several",
  "choice.correct",
  "choice.wrong",
  "choice.option_right",
  "choice.option_not_right",
  "help.step_right",
  "help.step_wrong",
  "help.also_accepted",
  "help.open_rule_card",
] as const;

type Key = (typeof KEYS)[number];

const DUTCH: Record<Key, string> = {
  "element.check": "Controleren",
  "element.hint": "Tip",
  "element.step_by_step": "Stap voor stap",
  "element.answer": "Antwoord",
  "choice.several": "Kies alle antwoorden die goed zijn.",
  "choice.correct": "Goed.",
  "choice.wrong": "Nog niet goed. Verander je antwoord en controleer het opnieuw, of open de hulp.",
  "choice.option_right": "Goed antwoord",
  "choice.option_not_right": "Niet goed",
  "help.step_right": "Goed.",
  "help.step_wrong": "Niet goed. Probeer een ander antwoord.",
  "help.also_accepted": "Ook goed:",
  "help.open_rule_card": "Open de regelkaart",
};

// Persian for the shorter messages. The others are shown in English, with no EN mark.
const PERSIAN: Partial<Record<Key, string>> = {
  "element.check": "بررسی",
  "element.hint": "راهنمایی",
  "element.step_by_step": "گام به گام",
  "element.answer": "پاسخ",
  "choice.correct": "درست است.",
  "choice.option_right": "پاسخ درست",
};

const STRETCHED = Object.fromEntries(KEYS.map((key) => [key, stretch(LIBRARY_ENGLISH[key]!)]));

/** The content of the stories: an instruction and options in the course language, with their English. */
export interface StoryContent {
  prompt: { tl: string; en: string };
  options: readonly { tl: string; en: string }[];
  hint: { tl: string; en: string };
  question: { tl: string; en: string };
  outcomes: readonly { tl: string; en: string }[];
  answer: string;
  note: string;
}

const ENGLISH_CONTENT = {
  prompt: "Choose the sentence that goes with the big house.",
  options: ["The house is big.", "The house is small.", "The houses are big."],
  hint: "Look at the size of the house.",
  question: "Is the house big?",
  outcomes: ["Yes", "No"],
  note: "Big is the size of the house in the picture.",
};

/** The course-language text of the stories in one language. */
interface CourseText {
  prompt: string;
  options: string[];
  hint: string;
  question: string;
  outcomes: string[];
  answer: string;
}

function content(tl: CourseText): StoryContent {
  const pair = (text: string, en: string) => ({ tl: text, en });
  return {
    prompt: pair(tl.prompt, ENGLISH_CONTENT.prompt),
    options: tl.options.map((text, index) => pair(text, ENGLISH_CONTENT.options[index]!)),
    hint: pair(tl.hint, ENGLISH_CONTENT.hint),
    question: pair(tl.question, ENGLISH_CONTENT.question),
    outcomes: tl.outcomes.map((text, index) => pair(text, ENGLISH_CONTENT.outcomes[index]!)),
    answer: tl.answer,
    note: ENGLISH_CONTENT.note,
  };
}

const CONTENT: Record<"nl" | "fa" | "stretched", StoryContent> = {
  nl: content({
    prompt: "Kies de zin die bij het grote huis past.",
    options: ["Het huis is groot.", "Het huis is klein.", "De huizen zijn groot."],
    hint: "Kijk naar de grootte van het huis.",
    question: "Is het huis groot?",
    outcomes: ["Ja", "Nee"],
    answer: "Het huis is groot.",
  }),
  fa: content({
    prompt: "جمله‌ای را انتخاب کنید که با خانهٔ بزرگ جور است.",
    options: ["خانه بزرگ است.", "خانه کوچک است.", "خانه‌ها بزرگ هستند."],
    hint: "به اندازهٔ خانه نگاه کنید.",
    question: "آیا خانه بزرگ است؟",
    outcomes: ["بله", "نه"],
    answer: "خانه بزرگ است.",
  }),
  stretched: content({
    prompt: stretch(ENGLISH_CONTENT.prompt),
    options: ENGLISH_CONTENT.options.map(stretch),
    hint: stretch(ENGLISH_CONTENT.hint),
    question: stretch(ENGLISH_CONTENT.question),
    outcomes: ENGLISH_CONTENT.outcomes.map(stretch),
    answer: stretch(ENGLISH_CONTENT.options[0]!),
  }),
};

function languageOf(lang: string): keyof typeof CONTENT {
  if (lang === "nl" || lang === "fa") return lang;
  return "stretched";
}

/** The content of the stories in the language of the story's catalogue. */
export function useStoryContent(): StoryContent {
  return CONTENT[languageOf(useCatalogue().lang)];
}

/** The catalogue of the story's language, with the interface text of the activity added. */
export function ActivityText({ children }: { children: ReactNode }) {
  const catalogue = useCatalogue();
  const language = languageOf(catalogue.lang);
  const added = language === "nl" ? DUTCH : language === "fa" ? PERSIAN : STRETCHED;
  return <MessagesProvider catalogue={{ ...catalogue, courseLanguage: { ...catalogue.courseLanguage, ...added } }}>{children}</MessagesProvider>;
}
