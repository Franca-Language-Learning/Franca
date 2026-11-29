/**
 * The design tokens by the names in the component contract (contracts/ui/components.ts), as CSS var() references to
 * the custom properties in tokens.css. The value for a `gap: Space` or `surface: Surface` prop is taken from here.
 * With the `satisfies` clauses, the type check fails when the contract has a name that is missing here.
 */
import type { Feedback, LanguageKind, Space, Surface, Underline } from "../../../contracts/ui/components";

/** Spacing steps for the gap props of Stack, Cluster and Grid. */
export const space = {
  "3xs": "var(--space-3xs)",
  "2xs": "var(--space-2xs)",
  xs: "var(--space-xs)",
  s: "var(--space-s)",
  m: "var(--space-m)",
  l: "var(--space-l)",
  xl: "var(--space-xl)",
  "2xl": "var(--space-2xl)",
} as const satisfies Record<Space, string>;

/** The background of each surface, and its border where it has one. */
export const surface = {
  paper: { background: "var(--surface-paper)" },
  "your-turn": { background: "var(--surface-your-turn)", border: "var(--surface-your-turn-edge)" },
  "rule-wash": { background: "var(--surface-rule-wash)", borderTop: "var(--surface-rule-wash-edge)" },
  reference: { background: "var(--surface-reference)", border: "var(--surface-reference-edge)" },
} as const satisfies Record<Surface, { background: string; border?: string; borderTop?: string }>;

/** The text colour of each kind of language. The rule kind uses the rule text colour; the ochre accent is for lines. */
export const languageColour = {
  word: "var(--color-word)",
  rule: "var(--color-rule-text)",
  sound: "var(--color-sound)",
  english: "var(--color-english)",
} as const satisfies Record<LanguageKind, string>;

/** A text-decoration value for each underline. */
export const underline = {
  link: "var(--underline-link)",
  "tappable-word": "var(--underline-tappable-word)",
  "grammar-focus": "var(--underline-grammar-focus)",
  "sound-to-watch": "var(--underline-sound-to-watch)",
  corrected: "var(--underline-corrected)",
} as const satisfies Record<Underline, string>;

/** How each kind of feedback looks. A correct answer has no colour of its own, and a hint is a strip with an ochre edge. */
export const feedback = {
  correct: { color: "var(--feedback-correct-color)", fontWeight: "var(--feedback-correct-weight)" },
  hint: { background: "var(--surface-hint)", borderInlineStart: "var(--surface-hint-edge)" },
} as const satisfies Record<Feedback, Record<string, string>>;
