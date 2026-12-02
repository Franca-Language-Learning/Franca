// The English interface text of the component library itself (story E13-004), by message key. A pack can give the
// course-language text for these keys like for any other. The text follows the writing rules in the language-standard
// skill, and an independent agent reviews it. Story E13-011 moves it into the English catalogue.

export const LIBRARY_ENGLISH: Readonly<Record<string, string>> = {
  // Added to the accessible name of a link that opens in a new tab, in brackets after the link's text.
  "control.opens_in_new_tab": "in a new tab",

  // The names of interface elements (catalogue_ui_element). A pack has their names in its ui.yaml, and the API gives
  // them in InterfaceText.elementNames. The message key is "element." and the element key. The English here is used
  // when the pack's interface text cannot be loaded (story E13-011).
  "element.step_warm_up": "Warm-up",
  "element.step_input": "Input",
  "element.step_notice": "Notice",
  "element.step_practise": "Practise",
  "element.step_your_turn": "Your turn",
  "element.step_wrap_up": "Wrap-up",
  "element.continue": "Continue",
  "element.stop": "Stop",
  "element.end_of_lesson": "End of the lesson",
  "element.english_switch": "English for everything",

  // The lesson player and its step navigation (story E15-001).
  "lesson.steps": "Steps of the lesson",
  // Added to the name of a step in the step navigation when all its activities are done.
  "lesson.step_done": "done",
  "lesson.progress": "Lesson progress",
  "lesson.activity_of": "Activity {index} of {count}",
  "lesson.mode_redo": "You are doing this lesson again.",
  "lesson.mode_preview": "This is a preview. Your answers are checked, and no new words are added to your reviews.",

  // The choice activity (story E15-006) and the help ladder (story E07-008). The four element names are in
  // catalogue_ui_element, so a pack can name them in its ui.yaml.
  "element.check": "Check",
  "element.hint": "Hint",
  "element.step_by_step": "Step by step",
  "element.answer": "Answer",
  // The name of the group of options when the activity has no instruction.
  "choice.options": "Answers to choose from",
  "choice.several": "Choose all the answers that are right.",
  "choice.correct": "Right.",
  "choice.wrong": "Not right yet. Change your answer and check it again, or open the help.",
  // A wrong answer given after the answer rung was opened. The activity is finished, and the right options are marked.
  "choice.answer_shown": "Not right. The right answer is marked.",
  "choice.option_right": "Right answer",
  "choice.option_not_right": "Not right",
  "help.step_right": "Right.",
  "help.step_wrong": "Not right. Try another answer.",
  "help.also_accepted": "Also accepted:",
  "help.open_rule_card": "Open the rule card",
};
