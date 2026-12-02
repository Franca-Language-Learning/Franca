import type { ControlText, MessageKey } from "../../../../contracts/ui/components";
import type { InterfaceText } from "../../api/client";
import type { MessageCatalogue } from "../../components/messages";

// The English interface text of the lesson page (story E15-001), by message key. A pack can give the text in the course
// language in InterfaceText.messages, under the same keys. The text follows the writing rules in the language-standard
// skill, and an independent agent reviews it. It is moved into the English catalogue in story E13-011.

export const LESSON_PAGE_ENGLISH = {
  "lesson.page_name": "Lesson",
  "lesson.loading": "Loading the lesson…",
  "lesson.not_found": "There is no such lesson in your courses. Check the address, or go back to the home page.",
  "lesson.not_loaded": "The lesson could not be loaded. Reload the page to try again.",
  "lesson.not_signed_in": "You are not signed in. Sign in, then open this lesson again.",
  "lesson.sign_in": "Sign in",
  "lesson.saving_not_available":
    "Saving is not available yet in this version of Franca. You can do the lesson, but your place in it is not kept when you leave.",
  "lesson.saving_not_started":
    "Your place in the lesson could not be saved. You can do the lesson, but your place in it is not kept when you leave. Reload the page to try again.",
  "lesson.saving_failed": "Your place in the lesson could not be saved. You can go on, and saving is tried again when you go to the next activity.",
  "lesson.previous_activity": "Previous activity",
  "lesson.stop_unsaved_title": "Your place is not saved",
  // The text of the dialog for Stop. Which one is shown depends on whether there is a run and why the place is not
  // saved (stopTextKey in LessonPage.tsx).
  "lesson.stop_unsaved_body": "If you stop now, you start this lesson from the beginning next time.",
  "lesson.stop_not_started_body": "If you stop now, you lose your place in this lesson.",
  "lesson.stop_behind_body": "If you stop now, you go on from an earlier activity next time.",
  "lesson.stop_anyway": "Stop anyway",
  "lesson.back_to_lesson": "Go back to the lesson",
  "lesson.end_body": "The summary of the lesson is not in Franca yet.",
  "lesson.back_home": "Back to the home page",
  // The placeholders of the activities that later stories fill in.
  "lesson.activity_not_built": "This activity is not in Franca yet. You can go on to the next one.",
  "activity.media": "Watch and listen",
  "activity.rule_card": "Rule card",
  // The rule card (story E15-004), while it is loading and when it cannot be loaded.
  "lesson.rule_card_loading": "Loading the rule card…",
  "lesson.rule_card_not_loaded": "The rule card could not be loaded. You can go on to the next activity, or reload the page to try again.",
  // The button that closes the rule card opened from the answer of a typed activity or a choice (story E15-004).
  "lesson.close_rule_card": "Close the rule card",
  "lesson.rule_card_not_loaded_in_dialog": "The rule card could not be loaded. You can close the rule card and go on with your answer.",
  "activity.typed": "Typed answer",
  "activity.choice": "Choose the answer",
  "activity.retrieval": "Recall the word",
  "activity.later": "Coming later",
  // The activities that take an answer: the typed answer and the choice (stories E15-005 and E15-006). Answers are
  // checked by the server, so they cannot be checked without a run. answer_not_checked is for an activity type that the
  // server does not check (verdict not_checked).
  "lesson.answer_no_run": "Your answer cannot be checked, because your place in the lesson is not saved. You can go on to the next activity.",
  "lesson.check_failed": "Your answer could not be checked. Try again in a moment.",
  "lesson.help_failed": "The help could not be loaded. Try again in a moment.",
  "lesson.answer_not_checked": "Your answer is saved. Answers to this activity are not checked.",
} as const;

export type LessonPageKey = keyof typeof LESSON_PAGE_ENGLISH;

/** A control text for one of the lesson page's keys. */
export function pageText(key: LessonPageKey, enMark?: ControlText["enMark"]): ControlText {
  return { messageKey: key as MessageKey, enMark };
}

/**
 * The message catalogue of the lesson page. The course-language text is the pack's messages and its element names,
 * under "element." and the element key. The English is the page's own, then the pack's English element names. When
 * the pack's interface text cannot be loaded, there is no course-language text, and the component library's English
 * names are used (src/components/messages/english.ts).
 */
export function lessonCatalogue(lang: string, interfaceText: InterfaceText | undefined): MessageCatalogue {
  const names = Object.entries(interfaceText?.elementNames ?? {});
  const courseLanguage: Record<string, string> = { ...interfaceText?.messages };
  const english: Record<string, string> = { ...LESSON_PAGE_ENGLISH };
  for (const [key, name] of names) {
    if (!name) continue;
    if (name.tl !== null) courseLanguage[`element.${key}`] = name.tl;
    english[`element.${key}`] = name.en;
  }
  return { lang, courseLanguage, english };
}
