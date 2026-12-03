/**
 * The component contract (story E01-002): the props of the shared interface components, agreed before the
 * interface lanes work in parallel. The components in client/src/components/ will be built to these types
 * (stories E13-002 to E13-004), and the design work uses the same names.
 *
 * Sources: design/interface-round-5.md (design language, EN marks, explanations inside a sentence) and
 * design/backend-and-technology-decisions.md (interface text, layout rules), in the project documents.
 *
 * These layout rules apply to all the components:
 * - Text containers have no fixed height, at most a minimum height.
 * - Children that hold text have min-width: 0 and overflow-wrap: anywhere, so long Dutch compounds wrap.
 * - Sizes are in rem and clamp(), and layout changes with container queries.
 * - A label, its control and its EN mark wrap as one unit.
 * - There is room for English up to 40% longer than the Dutch. This is tested with a pseudo-language that has
 *   its text stretched by 40%.
 */

import type { ReactNode } from "react";

// --- Interface text

/** A key in the message catalogues. Every visible string comes from a key, looked up in the course language and in English. */
export type MessageKey = string & { readonly __brand: "MessageKey" };

/** Values for an ICU message (plurals, numbers, dates and names). */
export type MessageValues = Record<string, string | number | Date>;

/**
 * How English is shown for a piece of target-language text when its EN mark is pressed:
 * - label: the label is replaced by its English
 * - sentence: the English is shown under the sentence
 */
export type TextKind = "label" | "sentence";

/**
 * The learner's setting for EN marks (Settings, round 5 decision R7):
 * - everywhere: a mark on every element
 * - content_only: marks on lesson content, none on the interface
 * - nowhere: no marks; English is still shown when the English switch in the header is on
 */
export type EnMarkSetting = "everywhere" | "content_only" | "nowhere";

/**
 * normal: the mark is in the Tab order.
 * faded: for labels that are on every screen (menu items, Begin, Open, Redo). The mark is at a third of its normal
 * opacity and out of the Tab order.
 */
export type EnMarkEmphasis = "normal" | "faded";

export interface TextProps {
  messageKey: MessageKey;
  values?: MessageValues;
  kind: TextKind;
  /** Whether the text is lesson content or interface text. The "content_only" EN mark setting depends on it. Default: "interface". */
  role?: "content" | "interface";
  enMark?: EnMarkEmphasis;
}

/** The switches in the header. They are per learner. */
export interface HeaderSwitches {
  /** English for every element: in place of labels, under sentences. */
  showAllEnglish: boolean;
  /** The grammar breakdown under every sentence (the G switch). */
  showAllBreakdowns: boolean;
}

// --- Design language

/**
 * Colours for the kinds of language:
 * - word: blue
 * - rule: ochre
 * - sound: terracotta
 * - english: cool grey
 */
export type LanguageKind = "word" | "rule" | "sound" | "english";

/**
 * Underlines and what they mean:
 * - link: ink, 1 px
 * - tappable-word: dotted blue, on a word that has a word card
 * - grammar-focus: ochre, 3 px
 * - sound-to-watch: dashed terracotta
 * - corrected: muted strikethrough on corrected learner text
 */
export type Underline = "link" | "tappable-word" | "grammar-focus" | "sound-to-watch" | "corrected";

/**
 * Surfaces:
 * - paper: content
 * - your-turn: the place where the learner answers, with the primary button in it; at most one per screen
 * - rule-wash: rule cards only, with an ochre top edge
 * - reference: a thin frame for reference panels
 */
export type Surface = "paper" | "your-turn" | "rule-wash" | "reference";

/**
 * There is no error state, and red is not used. A correct answer has an ink tick and the verdict word. A hint is a
 * strip with an ochre left edge.
 */
export type Feedback = "correct" | "hint";

/** Spacing steps, from the design tokens (story E13-002). */
export type Space = "3xs" | "2xs" | "xs" | "s" | "m" | "l" | "xl" | "2xl";

// --- Controls (on React Aria Components)

/** Text for a control: a message key, so the control has its EN mark. */
export interface ControlText {
  messageKey: MessageKey;
  values?: MessageValues;
  enMark?: EnMarkEmphasis;
}

export interface ButtonProps {
  label: ControlText;
  /**
   * primary: at most one per screen, in the your-turn surface.
   * secondary: a filled button for the other actions.
   * outline: a frame with at least 3:1 contrast against the background.
   * quiet: no frame.
   */
  variant: "primary" | "secondary" | "outline" | "quiet";
  onPress?: () => void;
  type?: "button" | "submit";
  isDisabled?: boolean;
  /** An icon before the label; decorative, so it has no text of its own. */
  icon?: ReactNode;
}

export interface LinkProps {
  label: ControlText;
  /** A path in the app, or an address outside it. */
  to: string;
  isExternal?: boolean;
}

export interface TextFieldProps {
  label: ControlText;
  description?: ControlText;
  errorMessage?: ControlText;
  value: string;
  onChange: (value: string) => void;
  /**
   * answer: a field for an answer in the target language. Spell check, autocorrect and autocapitalise are off,
   * and the field has the target language's lang attribute.
   */
  purpose: "answer" | "form";
  isRequired?: boolean;
  isDisabled?: boolean;
}

export interface Choice<Value extends string> {
  value: Value;
  label: ControlText;
  description?: ControlText;
}

/** A single choice from a few options, such as the rule depth (round 5 decision R8). */
export interface RadioGroupProps<Value extends string> {
  label: ControlText;
  options: readonly Choice<Value>[];
  value: Value;
  onChange: (value: Value) => void;
}

/** A single choice from many options. */
export interface SelectProps<Value extends string> {
  label: ControlText;
  options: readonly Choice<Value>[];
  value: Value | null;
  onChange: (value: Value) => void;
}

export interface CheckboxProps {
  label: ControlText;
  isSelected: boolean;
  onChange: (isSelected: boolean) => void;
}

/** An on or off setting that takes effect at once, such as the header switches. */
export interface SwitchProps {
  label: ControlText;
  isSelected: boolean;
  onChange: (isSelected: boolean) => void;
}

export interface Tab<Id extends string> {
  id: Id;
  label: ControlText;
  panel: ReactNode;
}

export interface TabsProps<Id extends string> {
  label: ControlText;
  tabs: readonly Tab<Id>[];
  selected: Id;
  onSelect: (id: Id) => void;
}

export interface DialogProps {
  title: ControlText;
  isOpen: boolean;
  onClose: () => void;
  children: ReactNode;
  /** alertdialog: a dialog that needs an answer before the learner goes on. */
  role?: "dialog" | "alertdialog";
}

/** A small panel attached to an element, such as the word card. Opened by hover or focus on desktop, and by a tap on touch. */
export interface PopoverProps {
  trigger: ReactNode;
  label: ControlText;
  children: ReactNode;
}

// --- Layout primitives

/** Children one above the other. */
export interface StackProps {
  gap: Space;
  children: ReactNode;
}

/** Children side by side, wrapping onto new lines as needed. */
export interface ClusterProps {
  gap: Space;
  align?: "start" | "center" | "end" | "baseline";
  justify?: "start" | "center" | "end" | "space-between";
  children: ReactNode;
}

/** Columns at least minColumn wide. When two columns do not fit, there is one column. */
export interface GridProps {
  gap: Space;
  minColumn: `${number}rem`;
  children: ReactNode;
}

/** A region with one of the surfaces. */
export interface PanelProps {
  surface: Surface;
  /** A heading for the region. It gives the region an accessible name, so screen readers list it as a landmark. */
  label?: ControlText;
  children: ReactNode;
}

// --- M1: the first lesson end to end (decision record 0004)
//
// Sources: the M1 stories in the backlog (E13-003, E14-001 to E14-003, E15-001 and E15-003 to E15-007, E07-008) and
// the API contract in contracts/openapi.yaml. The props hold what a component shows and the events it raises. Where a
// prop has a value from the API, such as a lesson status or a verdict, it has the API's values, so the client passes
// them on unchanged. client/src/contracts.test.ts compares these types with the generated API types.

/** Text from the language pack: in the course language, with its English where the pack has it. */
export interface ContentText {
  tl: string;
  en?: string;
}

/**
 * Text from the pack that may be in the course language, in English, or both, such as an instruction, a choice option
 * or the cue of a retrieval card. null where the pack has none.
 */
export interface PromptText {
  tl: string | null;
  en: string | null;
}

/** The six steps of a lesson, as in the pack's lesson files. */
export type LessonStep = "warm-up" | "input" | "notice" | "practise" | "your-turn" | "wrap-up";

/** A rung of the help ladder (story E07-008): 1 hint, 2 step by step, 3 answer. */
export type HelpRung = 1 | 2 | 3;

/** Text in English, with the course language where the pack has it (hints, notes, rule step questions). */
export interface EnglishFirstText {
  en: string;
  tl?: string;
}

/** A media file with a signed link from the API. */
export interface MediaSource {
  url: string;
  mime: string;
  /**
   * For pictures: the description for screen readers, in the course language, in English, or both, as in the API's
   * MediaRef.alt (story E13-014). Left out for a file that is not a picture or has no description.
   */
  alt?: PromptText;
}

/**
 * The small EN control beside a piece of course-language text (story E13-003). Pressing it shows the English: in
 * place of a label, under a sentence. All the marks on a screen are one Tab stop, moved between with the arrow keys
 * (round 5); the key E shows the English of the focused element.
 */
export interface EnMarkProps {
  /** The English that the mark shows. */
  english: string;
  kind: TextKind;
  isPressed: boolean;
  onPressedChange: (isPressed: boolean) => void;
  emphasis?: EnMarkEmphasis;
  /** The accessible name of the mark, from the catalogue, such as "English for: <text>". */
  label: ControlText;
}

/**
 * Course-language text from the pack with its EN mark (story E13-003). Interface text uses Text, with a message key.
 * The mark is not shown when there is no English, when the learner's setting is "nowhere", or when the setting is
 * "content_only" and the role is "interface".
 */
export interface ContentTextProps {
  text: ContentText;
  kind: TextKind;
  /** The BCP 47 code of the course language, put on the element's lang attribute. */
  lang: string;
  role?: "content" | "interface";
  enMark?: EnMarkEmphasis;
  /** Words in the text that open a word gloss card, by their range in text.tl in Unicode code points, as the API gives it. */
  tappableWords?: readonly { start: number; end: number; itemKey: string }[];
  onWordPress?: (itemKey: string) => void;
}

/** One step in the lesson's step navigation. */
export interface StepNavItem {
  step: LessonStep;
  label: ControlText;
  state: "done" | "current" | "to-do";
}

/**
 * The lesson's steps with where the learner is (story E15-001). It is a list of links in a nav landmark, and the
 * current step has aria-current="step". Any step can be opened: no step is locked.
 */
export interface StepNavProps {
  steps: readonly StepNavItem[];
  onSelect: (step: LessonStep) => void;
}

/**
 * The frame of the lesson player (story E15-001): the title, the step navigation, the progress through the
 * activities, and the activity in a your-turn surface. The answers given before the learner stops are kept, and the
 * run is resumed where the learner left off.
 */
export interface LessonPlayerProps {
  title: ContentText;
  steps: readonly StepNavItem[];
  /** The activity being shown, from 1, and the number of activities. Read out as "Activity 3 of 7". */
  activity: { index: number; count: number };
  mode: "learn" | "redo" | "preview";
  onSelectStep: (step: LessonStep) => void;
  onStop: () => void;
  onContinue: () => void;
  /** False while the current activity still needs an answer. */
  canContinue: boolean;
  children: ReactNode;
}

/**
 * The help ladder under an answer (story E07-008, in place of the ladder of E07-003). The rungs open in order, and
 * each one that is open stays shown. rung is the highest rung open; 0 when none is.
 */
export interface HelpLadderProps {
  rung: 0 | HelpRung;
  /** The rungs this gap has. Rung 3, the answer, is in the list for every gap. */
  available: readonly HelpRung[];
  onOpen: (rung: HelpRung) => void;
  hint?: EnglishFirstText;
  /** The steps of the rule for this exercise. The learner answers each step, and a wrong choice is named at once. */
  steps?: readonly {
    key: string;
    question: EnglishFirstText;
    outcomes: readonly { no: number; answer: EnglishFirstText }[];
    expectedOutcomeNo: number;
    chosenOutcomeNo?: number;
  }[];
  onChooseOutcome?: (stepKey: string, outcomeNo: number) => void;
  answer?: { text: string; alsoAccepted: readonly string[]; note?: EnglishFirstText };
  /** Opens the rule card that the answer links to. */
  onOpenRuleCard?: () => void;
}

/** A piece of a typed exercise: text, or a gap. */
export type AnswerSegment = { text: string } | { slot: number };

/** A remark from the checker on part of an answer. There is no red: a remark is a hint strip with an ochre edge. */
export interface AnswerRemark {
  slot: number;
  message: EnglishFirstText;
  /** The part of the answer the remark is about, underlined: start and end in Unicode code points. */
  span?: [start: number, end: number];
  errorType?: string;
}

/**
 * A typed answer with the help ladder (story E15-005). Each gap is a text field with purpose "answer". On desktop, the
 * learner presses Enter to check the answer. After a check, a correct answer has an ink tick and the verdict word.
 */
export interface TypedAnswerProps {
  prompt?: PromptText;
  segments: readonly AnswerSegment[];
  /** The English of the whole sentence, for its EN mark. */
  sentenceEnglish?: string;
  lang: string;
  values: Readonly<Record<number, string>>;
  onChange: (slot: number, value: string) => void;
  onCheck: () => void;
  isChecking: boolean;
  /** null until the answer is checked. almost: accepted with a typo or an accent slip, which is shown. */
  verdict: "correct" | "almost" | "wrong" | null;
  /** The preferred answer for each gap, shown with a correct or almost verdict. */
  expected?: Readonly<Record<number, string>>;
  remarks: readonly AnswerRemark[];
  /** The help ladder of each gap, by gap number. */
  ladders: Readonly<Record<number, HelpLadderProps>>;
  /** Opens a panel where the learner says why they answered as they did ("explain my answer"). */
  onExplain?: () => void;
}

/** One option of a choice activity. */
export interface ChoiceActivityOption {
  no: number;
  text: PromptText;
  /** Given after the check. */
  result?: { correct: boolean; feedback?: EnglishFirstText };
}

/**
 * Choice, true or false, and structured input (story E15-006). One answer is a radio group and several are a
 * checkbox group, from React Aria Components. The result is shown at once after the check.
 */
export interface ChoiceActivityProps {
  prompt?: PromptText;
  options: readonly ChoiceActivityOption[];
  multiple: boolean;
  lang: string;
  selected: readonly number[];
  onChange: (selected: number[]) => void;
  onCheck: () => void;
  verdict: "correct" | "wrong" | null;
  /** The help ladder of the choice (gap 0 in getHelp). */
  ladder: HelpLadderProps;
}

/**
 * A retrieval card for a new word (story E15-007): the cue, a field for the word, then the word with its audio. The
 * grade is inferred by the server, so there are no rating buttons.
 */
export interface RetrievalCardProps {
  direction: "recall" | "recognise";
  cue: PromptText;
  picture?: MediaSource;
  lang: string;
  value: string;
  onChange: (value: string) => void;
  onCheck: () => void;
  verdict: "correct" | "almost" | "wrong" | null;
  /**
   * Shown after the check, with the audio. The text is `expected` from the slot's result. On a recall card the audio
   * is `expectedAudio` from the same result, because the lesson and the review queue have neither the word nor its
   * recording (decision record 0010). On a recognition card it is the card's `audio`.
   */
  answer?: { text: string; audio?: MediaSource };
  ladder: HelpLadderProps;
}

/**
 * One section of a rule explanation. bodyEnHtml and bodyTlHtml are the HTML from getRuleCard, which the pack builder
 * rendered from Markdown and sanitised with nh3 when the pack was built (decision record 0009). Trusted Types refuse
 * an HTML string, so the RuleCard component inserts it through a Trusted Types policy, which story E15-004 adds to
 * the Content-Security-Policy in infra/caddy/Caddyfile. The API's Markdown fields (bodyEnMd, bodyTlMd) are deprecated
 * and are not passed to the component.
 */
export interface RuleCardSection {
  section: "concept" | "elements" | "how_it_works" | "variations" | "exceptions" | "common_errors" | "contrast_and_varieties";
  bodyEnHtml: string;
  bodyTlHtml?: string;
}

/**
 * A rule card on the rule-wash surface (story E15-004), at the short, full or technical depth, beside its examples.
 * The depth control is a radio group (round 5 decision R8). In the examples, the part of the sentence the rule is about
 * has the grammar-focus underline.
 */
export interface RuleCardProps {
  title: ContentText;
  depth: "short" | "full" | "technical";
  onDepthChange: (depth: "short" | "full" | "technical") => void;
  /** The sections at the chosen depth, in template order. */
  sections: readonly RuleCardSection[];
  /** focus: the part with the grammar-focus underline, start and end in Unicode code points of text.tl. */
  examples: readonly { text: ContentText; worked: boolean; focus?: [start: number, end: number] }[];
  lang: string;
}

/**
 * The word gloss card in a popover (story E15-003): the word, its phonemic transcription and audio, its word class,
 * its meaning, a variety note, and a button that adds it to the next review.
 */
export interface WordGlossCardProps {
  lemma: string;
  lang: string;
  /** The word class, from the catalogue, such as "noun". */
  wordClass: ControlText;
  /** The article that goes with a noun, where the language has one. */
  article?: string;
  pronunciations: readonly { variety: string; ipa?: string; audio?: MediaSource; speaker?: string }[];
  meanings: readonly { gloss: string; definition?: string; variety?: string }[];
  varietyNote?: EnglishFirstText;
  inReview: boolean;
  onAddToReview: () => void;
}

/** A word in a transcript line, as the API gives it. start and end are in Unicode code points of the line's text. */
export interface TranscriptWord {
  start: number;
  end: number;
  startMs: number;
  endMs: number;
  /** The word's item, for its word card. */
  itemKey: string | null;
  /** The grammar point the word shows, for the G switch. */
  grammarKey: string | null;
}

/**
 * Watch and listen (stories E15-002 and E15-016), in one of three variants. Captions are on by default. Each line can
 * be played again, and the speed can be slowed to 0.75. Beside the player is a label with who speaks and their variety.
 */
export interface WatchAndListenProps {
  variant: "library_clip" | "audio_with_photos" | "recording";
  media: MediaSource;
  photos: readonly MediaSource[];
  speakers: readonly { name: string; varietyName: string; voice: "recorded" | "synthetic" }[];
  lines: readonly { no: number; startMs: number; endMs: number; speaker: string | null; text: ContentText; words: readonly TranscriptWord[] }[];
  lang: string;
  captions: boolean;
  onCaptionsChange: (captions: boolean) => void;
  speed: 1 | 0.75;
  onSpeedChange: (speed: 1 | 0.75) => void;
  onReplayLine: (lineNo: number) => void;
  onWordPress: (itemKey: string) => void;
  /** Shows the grammar breakdown under each line when the G switch is on. */
  showBreakdowns: boolean;
}

/**
 * The result of a review answer (story E14-006): the grade, which the learner does not choose, and when the card comes
 * back. A change-grade link (story E05-011) is shown when gradeChangeable is true.
 */
export interface ReviewResultProps {
  grade: 1 | 2 | 3 | 4;
  gradeName: "again" | "hard" | "good" | "easy";
  nextDueAt: Date;
  gradeChangeable: boolean;
  /** False when the answer did not change the card's schedule. */
  scheduleUpdated: boolean;
}

/** The end of a review session (story E14-006). */
export interface ReviewSummaryProps {
  answered: number;
  correct: number;
  again: number;
  byKind: readonly { kind: string; answered: number; correct: number }[];
  dueCount: number;
  nextDueAt?: Date;
  onFinish: () => void;
}

/** The lesson to do next, on the course home (stories E14-001 and E06-002). */
export interface UpNextCardProps {
  title: ContentText;
  unitTitle: ContentText;
  estimatedMinutes?: number;
  /** resume: an unfinished run. finished: there is no next lesson, and the card says so. */
  reason: "resume" | "next" | "finished";
  onBegin: () => void;
}

/** A lesson's progress, as shown in the roadmap and the unit overview. No lesson is locked. */
export type LessonStatus = "not_started" | "started" | "completed" | "skipped";

/** The units of the course with the learner's progress, on the course home (story E14-001). */
export interface UnitRoadmapProps {
  units: readonly {
    key: string;
    title: ContentText;
    lessonsDone: number;
    lessonCount: number;
    isCurrent: boolean;
  }[];
  onOpenUnit: (unitKey: string) => void;
}

/** The review part of the course home (stories E14-001 and E14-006). */
export interface ReviewDueProps {
  dueCount: number;
  /** When the next card falls due, shown when none is due now. */
  nextDueAt?: Date;
  onStartReview: () => void;
}

/** One lesson in the unit overview's table. */
export interface UnitLessonRow {
  key: string;
  title: ContentText;
  role: "core" | "fluency" | "culture" | "capstone" | "checkpoint" | "recap";
  status: LessonStatus;
  estimatedMinutes?: number;
  teaches: readonly ContentText[];
  /** What the lesson builds on, with the lesson it was taught in. */
  buildsOn: readonly { item: ContentText; taughtIn?: ContentText }[];
  returnsIn: readonly ContentText[];
}

/**
 * The unit overview (story E14-002): the core lessons in a table, then the other lessons in the theme. Each row has
 * its actions (begin, continue, redo, preview), and the table can be used with the keyboard alone.
 */
export interface UnitOverviewProps {
  title: ContentText;
  canDos: readonly EnglishFirstText[];
  lessons: readonly UnitLessonRow[];
  onLesson: (lessonKey: string, action: "begin" | "continue" | "redo" | "preview") => void;
}

/**
 * The end of a lesson (story E14-003): what the learner can now do, the new items, a field for their own sentence,
 * how the lesson felt, when the first review is due, and the next lesson.
 */
export interface EndOfLessonProps {
  title: ContentText;
  canDos: readonly EnglishFirstText[];
  newItems: readonly ContentText[];
  answers: { total: number; rightFirstTime: number; withHelp: number };
  firstReviewAt?: Date;
  ownSentence: string;
  onOwnSentenceChange: (value: string) => void;
  difficulty: "too_easy" | "about_right" | "too_hard" | null;
  onDifficultyChange: (difficulty: "too_easy" | "about_right" | "too_hard") => void;
  next?: { title: ContentText; onBegin: () => void };
  onFinish: () => void;
}

// --- The components, by name

/** The shared components and their props. A component in client/src/components/ will be typed with its entry here. */
export interface Components {
  Text: TextProps;
  Button: ButtonProps;
  Link: LinkProps;
  TextField: TextFieldProps;
  RadioGroup: RadioGroupProps<string>;
  Select: SelectProps<string>;
  Checkbox: CheckboxProps;
  Switch: SwitchProps;
  Tabs: TabsProps<string>;
  Dialog: DialogProps;
  Popover: PopoverProps;
  Stack: StackProps;
  Cluster: ClusterProps;
  Grid: GridProps;
  Panel: PanelProps;
  EnMark: EnMarkProps;
  ContentText: ContentTextProps;
  LessonPlayer: LessonPlayerProps;
  StepNav: StepNavProps;
  TypedAnswer: TypedAnswerProps;
  HelpLadder: HelpLadderProps;
  ChoiceActivity: ChoiceActivityProps;
  RetrievalCard: RetrievalCardProps;
  RuleCard: RuleCardProps;
  WordGlossCard: WordGlossCardProps;
  WatchAndListen: WatchAndListenProps;
  ReviewResult: ReviewResultProps;
  ReviewSummary: ReviewSummaryProps;
  UpNextCard: UpNextCardProps;
  UnitRoadmap: UnitRoadmapProps;
  ReviewDue: ReviewDueProps;
  UnitOverview: UnitOverviewProps;
  EndOfLesson: EndOfLessonProps;
}
