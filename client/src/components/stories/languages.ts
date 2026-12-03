// The languages of the component library's stories (story E13-004). The Dutch and Persian text was written for these
// stories and is not taken from a course source (decision record 0007). The stretched pseudo-language has the English
// with accents and 40% more letters, for the layout rule that English can be up to 40% longer than the course language.
import type { ControlText, MessageKey } from "../../../../contracts/ui/components";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import type { MessageCatalogue } from "../messages";

/** The English of the stories' interface text, by message key. */
export const ENGLISH = {
  "story.check": "Check",
  "story.continue": "Continue",
  "story.stop": "Stop",
  "story.more": "More about this word",
  "story.unit_overview": "Unit overview",
  "story.source": "Source of the text",
  "story.answer": "Your answer",
  "story.answer_note": "Type the word with its article.",
  "story.name": "Your name",
  "story.name_missing": "Type your name.",
  "story.depth": "Explanation",
  "story.depth_short": "Short",
  "story.depth_full": "Full",
  "story.depth_full_note": "With examples",
  "story.depth_technical": "Technical",
  "story.variety": "Variety",
  "story.variety_nl": "Netherlands",
  "story.variety_be": "Belgium",
  "story.variety_sr": "Suriname",
  "story.audio": "Play the sound after each answer",
  "story.captions": "Captions",
  "story.parts": "Parts of the lesson",
  "story.tab_text": "Text",
  "story.tab_words": "Words",
  "story.tab_rule": "Rule",
  "story.stop_title": "Stop the lesson?",
  "story.stop_body": "Your answers so far are kept.",
  "story.word_card": "Word card",
  "story.word": "house",
  "story.your_turn": "Your turn",
  "story.sentence": "The house is big.",
  "story.english_switch": "English for everything",
  // The lesson player and its step navigation (story E15-001).
  "story.lesson_title": "At the market",
  "element.step_input": "Input",
  "element.step_notice": "Notice",
  "element.step_practise": "Practise",
  "element.step_your_turn": "Your turn",
  "element.continue": "Continue",
  "element.stop": "Stop",
  "lesson.steps": "Steps of the lesson",
  "lesson.step_done": "done",
  "lesson.progress": "Lesson progress",
  "lesson.activity_of": "Activity {index} of {count}",
  // The rule card (story E15-004).
  "element.depth_short": "Short",
  "element.depth_full": "Full",
  "element.depth_technical": "Technical",
  "rule_card.depth": "Explanation",
  "rule_card.section.concept": "The idea",
  "rule_card.section.how_it_works": "How it works",
  "rule_card.examples": "Examples",
  "rule_card.focus_note": "The part of an example that the rule is about is underlined.",
  "rule_card.worked_example": "Worked example",
  // The typed answer and the help ladder (story E15-005).
  "story.house_is": "The house is ",
  "story.full_stop": ".",
  "story.big": "big",
  "story.hint": "Think about what the house is like.",
  "story.step_question": "Is the missing word an adjective?",
  "story.yes": "Yes",
  "story.no": "No",
  "story.remark": "Check the end of the word.",
  "element.check": "Check",
  "element.hint": "Hint",
  "element.step_by_step": "Step by step",
  "element.answer": "Answer",
  "typed.answer": "Your answer",
  "typed.wrong": "Not right yet",
  "typed.remarks": "Remarks on your answer",
  // The retrieval card (story E15-007).
  "typed.correct": "Right",
  "retrieval.word": "The word",
  "retrieval.listen": "Listen to the word",
  "help.step_of": "Step {number} of {count}",
  "help.your_choice": "Your choice",
  "help.right_choice": "The right choice",
  // The choice activity (story E15-006).
  "story.choose_sentence": "Choose the sentence that goes with the big house.",
  "story.house_small": "The house is small.",
  "story.houses_big": "The houses are big.",
  "story.small_house_feedback": "This sentence is about a small house.",
  "choice.several": "Choose all the answers that are right.",
  "choice.correct": "Right",
  "choice.wrong": "Not right yet. Change your answer and check it again, or open the help.",
  "choice.option_right": "Right answer",
  "choice.option_not_right": "Not right",
} as const;

export type StoryKey = keyof typeof ENGLISH;

const DUTCH: Record<StoryKey, string> = {
  "story.check": "Controleren",
  "story.continue": "Doorgaan",
  "story.stop": "Stoppen",
  "story.more": "Meer over dit woord",
  "story.unit_overview": "Overzicht van het thema",
  "story.source": "Bron van de tekst",
  "story.answer": "Jouw antwoord",
  "story.answer_note": "Typ het woord met het lidwoord.",
  "story.name": "Je naam",
  "story.name_missing": "Typ je naam.",
  "story.depth": "Uitleg",
  "story.depth_short": "Kort",
  "story.depth_full": "Volledig",
  "story.depth_full_note": "Met voorbeelden",
  "story.depth_technical": "Taalkundig",
  "story.variety": "Variant",
  "story.variety_nl": "Nederland",
  "story.variety_be": "België",
  "story.variety_sr": "Suriname",
  "story.audio": "Het geluid afspelen na elk antwoord",
  "story.captions": "Ondertitels",
  "story.parts": "Delen van de les",
  "story.tab_text": "Tekst",
  "story.tab_words": "Woorden",
  "story.tab_rule": "Regel",
  "story.stop_title": "Stoppen met de les?",
  "story.stop_body": "Je antwoorden tot nu toe worden bewaard.",
  "story.word_card": "Woordkaart",
  "story.word": "huis",
  "story.your_turn": "Jouw beurt",
  "story.sentence": "Het huis is groot.",
  "story.english_switch": "Alles in het Engels",
  "story.lesson_title": "Op de markt",
  "element.step_input": "Luisteren en lezen",
  "element.step_notice": "Opmerken",
  "element.step_practise": "Oefenen",
  "element.step_your_turn": "Jouw beurt",
  "element.continue": "Doorgaan",
  "element.stop": "Stoppen",
  "lesson.steps": "Stappen van de les",
  "lesson.step_done": "klaar",
  "lesson.progress": "Voortgang in de les",
  "lesson.activity_of": "Opdracht {index} van {count}",
  "element.depth_short": "Kort",
  "element.depth_full": "Volledig",
  "element.depth_technical": "Taalkundig",
  "rule_card.depth": "Uitleg",
  "rule_card.section.concept": "Het idee",
  "rule_card.section.how_it_works": "Zo werkt het",
  "rule_card.examples": "Voorbeelden",
  "rule_card.focus_note": "Het deel van een voorbeeld waar de regel over gaat, is onderstreept.",
  "rule_card.worked_example": "Uitgewerkt voorbeeld",
  "story.house_is": "Het huis is ",
  "story.full_stop": ".",
  "story.big": "groot",
  "story.hint": "Denk na over hoe het huis is.",
  "story.step_question": "Is het ontbrekende woord een bijvoeglijk naamwoord?",
  "story.yes": "Ja",
  "story.no": "Nee",
  "story.remark": "Kijk naar het einde van het woord.",
  "element.check": "Controleren",
  "element.hint": "Tip",
  "element.step_by_step": "Stap voor stap",
  "element.answer": "Antwoord",
  "typed.answer": "Jouw antwoord",
  "typed.wrong": "Nog niet goed",
  "typed.remarks": "Opmerkingen bij je antwoord",
  "typed.correct": "Goed",
  "retrieval.word": "Het woord",
  "retrieval.listen": "Luister naar het woord",
  "help.step_of": "Stap {number} van {count}",
  "help.your_choice": "Jouw keuze",
  "help.right_choice": "De goede keuze",
  "story.choose_sentence": "Kies de zin die bij het grote huis past.",
  "story.house_small": "Het huis is klein.",
  "story.houses_big": "De huizen zijn groot.",
  "story.small_house_feedback": "Deze zin gaat over een klein huis.",
  "choice.several": "Kies alle antwoorden die goed zijn.",
  "choice.correct": "Goed",
  "choice.wrong": "Nog niet goed. Verander je antwoord en controleer het opnieuw, of open de hulp.",
  "choice.option_right": "Goed antwoord",
  "choice.option_not_right": "Niet goed",
};

const PERSIAN: Record<StoryKey, string> = {
  "story.check": "بررسی",
  "story.continue": "ادامه",
  "story.stop": "توقف",
  "story.more": "دربارهٔ این واژه",
  "story.unit_overview": "نمای کلی واحد",
  "story.source": "منبع متن",
  "story.answer": "پاسخ شما",
  "story.answer_note": "واژه را با حرف تعریف آن بنویسید.",
  "story.name": "نام شما",
  "story.name_missing": "نام خود را بنویسید.",
  "story.depth": "توضیح",
  "story.depth_short": "کوتاه",
  "story.depth_full": "کامل",
  "story.depth_full_note": "با مثال",
  "story.depth_technical": "فنی",
  "story.variety": "گونه",
  "story.variety_nl": "هلند",
  "story.variety_be": "بلژیک",
  "story.variety_sr": "سورینام",
  "story.audio": "پخش صدا پس از هر پاسخ",
  "story.captions": "زیرنویس",
  "story.parts": "بخش‌های درس",
  "story.tab_text": "متن",
  "story.tab_words": "واژه‌ها",
  "story.tab_rule": "قاعده",
  "story.stop_title": "درس را متوقف می‌کنید؟",
  "story.stop_body": "پاسخ‌های شما تا اینجا نگه داشته می‌شوند.",
  "story.word_card": "کارت واژه",
  "story.word": "خانه",
  "story.your_turn": "نوبت شما",
  "story.sentence": "خانه بزرگ است.",
  "story.english_switch": "همه به انگلیسی",
  "story.lesson_title": "در بازار",
  "element.step_input": "شنیدن و خواندن",
  "element.step_notice": "توجه",
  "element.step_practise": "تمرین",
  "element.step_your_turn": "نوبت شما",
  "element.continue": "ادامه",
  "element.stop": "توقف",
  "lesson.steps": "مراحل درس",
  "lesson.step_done": "انجام شد",
  "lesson.progress": "پیشرفت درس",
  "lesson.activity_of": "فعالیت {index} از {count}",
  "element.depth_short": "کوتاه",
  "element.depth_full": "کامل",
  "element.depth_technical": "فنی",
  "rule_card.depth": "توضیح",
  "rule_card.section.concept": "ایده",
  "rule_card.section.how_it_works": "چگونه کار می‌کند",
  "rule_card.examples": "مثال‌ها",
  "rule_card.focus_note": "بخشی از مثال که قاعده دربارهٔ آن است، زیرش خط کشیده شده است.",
  "rule_card.worked_example": "مثال حل‌شده",
  "story.house_is": "خانه ",
  "story.full_stop": " است.",
  "story.big": "بزرگ",
  "story.hint": "به این فکر کنید که خانه چگونه است.",
  "story.step_question": "آیا واژهٔ جاافتاده صفت است؟",
  "story.yes": "بله",
  "story.no": "نه",
  "story.remark": "به پایان واژه نگاه کنید.",
  "element.check": "بررسی",
  "element.hint": "راهنمایی",
  "element.step_by_step": "گام به گام",
  "element.answer": "پاسخ",
  "typed.answer": "پاسخ شما",
  "typed.wrong": "هنوز درست نیست",
  "typed.remarks": "نکته‌هایی دربارهٔ پاسخ شما",
  "typed.correct": "درست",
  "retrieval.word": "واژه",
  "retrieval.listen": "به واژه گوش دهید",
  "help.step_of": "گام {number} از {count}",
  "help.your_choice": "انتخاب شما",
  "help.right_choice": "انتخاب درست",
  "story.choose_sentence": "جمله‌ای را انتخاب کنید که با خانهٔ بزرگ جور است.",
  "story.house_small": "خانه کوچک است.",
  "story.houses_big": "خانه‌ها بزرگ هستند.",
  "story.small_house_feedback": "این جمله دربارهٔ یک خانهٔ کوچک است.",
  "choice.several": "همهٔ پاسخ‌های درست را انتخاب کنید.",
  "choice.correct": "درست",
  "choice.wrong": "هنوز درست نیست. پاسخ خود را تغییر دهید و دوباره بررسی کنید، یا راهنما را باز کنید.",
  "choice.option_right": "پاسخ درست",
  "choice.option_not_right": "درست نیست",
};

const ACCENTED: Readonly<Record<string, string>> = {
  a: "á", e: "é", i: "í", o: "ö", u: "ü", y: "ý", c: "ç", n: "ñ", s: "š", z: "ž",
  A: "Á", E: "É", I: "Í", O: "Ö", U: "Ü", Y: "Ý", C: "Ç", N: "Ñ", S: "Š", Z: "Ž",
};

/**
 * The pseudo-language form of a text: each letter with an accent where it has one, then a tail of extra letters, so the
 * text is at least 40% longer. Placeholders such as {name} are kept as they are.
 */
export function stretch(text: string): string {
  const accented = text.replace(/\{\w+\}|./gsu, (piece) => (piece.length > 1 && piece.startsWith("{") ? piece : (ACCENTED[piece] ?? piece)));
  const length = [...text].length;
  const extra = Math.ceil(length * 1.4) - length;
  return extra > 0 ? `${accented}${"·".repeat(extra)}` : accented;
}

function catalogue(lang: string, courseLanguage: Record<StoryKey, string>): MessageCatalogue {
  return { lang, courseLanguage, english: ENGLISH };
}

const STRETCHED = Object.fromEntries(Object.entries(ENGLISH).map(([key, english]) => [key, stretch(english)])) as Record<StoryKey, string>;

/** How a story is shown in one of its languages. */
export interface StoryLanguage {
  /** The name of the story in each story file. */
  storyName: "Dutch" | "English" | "Stretched" | "RightToLeft";
  catalogue: MessageCatalogue;
  /** The locale of React Aria, which gives the direction for the arrow keys and the overlays. */
  locale: string;
  dir: "ltr" | "rtl";
  /** Whether the header switch is on, so that every element is in English. */
  showAllEnglish: boolean;
}

export const STORY_LANGUAGES = {
  nl: { storyName: "Dutch", catalogue: catalogue("nl", DUTCH), locale: "nl-NL", dir: "ltr", showAllEnglish: false },
  en: { storyName: "English", catalogue: catalogue("nl", DUTCH), locale: "en-GB", dir: "ltr", showAllEnglish: true },
  stretched: { storyName: "Stretched", catalogue: catalogue(FIXTURE_LANG, STRETCHED), locale: "en-GB", dir: "ltr", showAllEnglish: false },
  rtl: { storyName: "RightToLeft", catalogue: catalogue("fa", PERSIAN), locale: "fa-IR", dir: "rtl", showAllEnglish: false },
} as const satisfies Record<string, StoryLanguage>;

export type StoryLanguageName = keyof typeof STORY_LANGUAGES;

/** A control text for one of the stories' keys. */
export function storyText(key: StoryKey, enMark?: ControlText["enMark"]): ControlText {
  return { messageKey: key as MessageKey, enMark };
}

/** The parameters of a story in one of the languages, for the decorator in .storybook/preview.tsx. */
export const inLanguage = (language: StoryLanguageName) => ({ parameters: { language } });
