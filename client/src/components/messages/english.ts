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

  // The rule card (story E15-004). The names of the depths are interface elements, which a pack names in its ui.yaml.
  "element.depth_short": "Short",
  "element.depth_full": "Full",
  "element.depth_technical": "Technical",
  "rule_card.depth": "Explanation",
  "rule_card.section.concept": "The idea",
  "rule_card.section.elements": "The parts",
  "rule_card.section.how_it_works": "How it works",
  "rule_card.section.variations": "Variations",
  "rule_card.section.exceptions": "Exceptions",
  "rule_card.section.common_errors": "Common mistakes",
  "rule_card.section.contrast_and_varieties": "Contrasts and varieties",
  "rule_card.no_explanation": "There is no explanation at this depth. Choose another depth.",
  "rule_card.examples": "Examples",
  "rule_card.focus_note": "The part of an example that the rule is about is underlined.",
  "rule_card.worked_example": "Worked example",

  // The lesson player and its step navigation (story E15-001).
  "lesson.steps": "Steps of the lesson",
  // Added to the name of a step in the step navigation when all its activities are done.
  "lesson.step_done": "done",
  "lesson.progress": "Lesson progress",
  "lesson.activity_of": "Activity {index} of {count}",
  "lesson.mode_redo": "You are doing this lesson again.",
  "lesson.mode_preview": "This is a preview. Your answers are checked, and no new words are added to your reviews.",
};
