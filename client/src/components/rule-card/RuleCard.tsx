import { useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { Choice, Components, ContentText as ContentTextValue, ControlText, MessageKey, RuleCardProps, RuleCardSection } from "../../../../contracts/ui/components";
import { RadioGroup, useControlLabel } from "../controls";
import { ContentText, EnMark, enMarkLabel, hasEnMark, SentenceEnglish, sectionEnMarkLabel, useEnglishLayer } from "../en-marks";
import { Text } from "../messages";
import { ruleHtmlFragment } from "./rule-html";
import "./rule-card.css";

type Depth = RuleCardProps["depth"];

const message = (key: string): ControlText => ({ messageKey: key as MessageKey });

/** The depths in the order of the radio group, with the names of their interface elements (ui.yaml in the pack). */
const DEPTHS: readonly Choice<Depth>[] = [
  { value: "short", label: message("element.depth_short") },
  { value: "full", label: message("element.depth_full") },
  { value: "technical", label: message("element.depth_technical") },
];

/**
 * The rule-card HTML as elements, in a block of its own. The HTML is cleaned and made into elements of the page by
 * ruleHtmlFragment (rule-html.ts), and React has no children in the block, so the two do not get in each other's way.
 */
function RuleHtml({ html, lang, className }: { html: string; lang: string; className: string }) {
  const block = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    block.current?.replaceChildren(ruleHtmlFragment(html));
  }, [html]);
  return <div ref={block} className={`rule-card__html ${className}`} lang={lang} />;
}

/**
 * One section of the explanation under its name. A section with course-language text shows it, with an EN mark that
 * shows the English under it. The mark is given the kind "label", so that the mark itself does not add the English as
 * plain text: the English is HTML, which is shown here. A section with English only shows the English, with no mark.
 */
function Section({ section, lang }: { section: RuleCardSection; lang: string }) {
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  const { label, mark: nameMark, name } = useControlLabel(message(`rule_card.section.${section.section}`));
  const target = section.bodyTlHtml ? section.bodyTlHtml : null;
  const withMark = target !== null && hasEnMark(enMarkSetting, "content");
  const showsEnglish = target === null || showAllEnglish || (withMark && isPressed);
  const englishText = useMemo(() => ruleHtmlFragment(section.bodyEnHtml).textContent ?? "", [section.bodyEnHtml]);
  return (
    <div className="rule-card__section">
      <span className="rule-card__heading-row">
        <h4 className="rule-card__section-name">{label}</h4>
        {nameMark}
      </span>
      {target !== null && <RuleHtml html={target} lang={lang} className="rule-card__body" />}
      {withMark && <EnMark english={englishText} kind="label" isPressed={isPressed} onPressedChange={setPressed} label={sectionEnMarkLabel(name)} />}
      {showsEnglish && <RuleHtml html={section.bodyEnHtml} lang="en" className={target === null ? "rule-card__body" : "rule-card__body rule-card__body--english"} />}
    </div>
  );
}

/**
 * The example's text in pieces, with the focus as the middle piece. The focus counts Unicode code points, as the API
 * gives it, so a character outside the Basic Multilingual Plane counts as one. A focus that is empty, is reversed or
 * goes past the end of the text gives the text as one piece.
 */
function focusPieces(text: string, focus: readonly [number, number] | undefined): { before: string; focus: string; after: string } | null {
  if (!focus) return null;
  const codePoints = Array.from(text);
  const [start, end] = focus;
  if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || start >= end || end > codePoints.length) return null;
  return { before: codePoints.slice(0, start).join(""), focus: codePoints.slice(start, end).join(""), after: codePoints.slice(end).join("") };
}

/**
 * An example sentence in the course language with its EN mark, as ContentText shows a sentence. The part that the
 * rule is about is a mark element with the grammar-focus underline.
 */
function ExampleSentence({ text, focus, lang }: { text: ContentTextValue; focus?: readonly [number, number]; lang: string }) {
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  const english = text.en ? text.en : null;
  const withMark = english !== null && hasEnMark(enMarkSetting, "content");
  const pieces = focusPieces(text.tl, focus);
  return (
    <span className="content-text content-text--sentence">
      <span className="content-text__target" lang={lang}>
        {pieces ? (
          <>
            {pieces.before}
            <mark className="rule-card__focus">{pieces.focus}</mark>
            {pieces.after}
          </>
        ) : (
          text.tl
        )}
      </span>
      {withMark ? (
        <EnMark english={english} kind="sentence" isPressed={isPressed} onPressedChange={setPressed} label={enMarkLabel(text.tl)} />
      ) : (
        english !== null && showAllEnglish && <SentenceEnglish english={english} />
      )}
    </span>
  );
}

function Examples({ examples, lang }: Pick<RuleCardProps, "examples" | "lang">) {
  const headingId = useId();
  const { label, mark } = useControlLabel(message("rule_card.examples"));
  const anyFocus = examples.some((example) => focusPieces(example.text.tl, example.focus) !== null);
  return (
    <div className="rule-card__section">
      <span className="rule-card__heading-row">
        <h4 id={headingId} className="rule-card__section-name">
          {label}
        </h4>
        {mark}
      </span>
      {anyFocus && (
        <p className="rule-card__note">
          <Text messageKey={"rule_card.focus_note" as MessageKey} kind="sentence" />
        </p>
      )}
      <ul className="rule-card__examples" aria-labelledby={headingId}>
        {examples.map((example, index) => (
          <li key={index} className="rule-card__example">
            {example.worked && (
              <span className="rule-card__worked">
                <Text messageKey={"rule_card.worked_example" as MessageKey} kind="label" enMark="faded" />
              </span>
            )}
            <ExampleSentence text={example.text} focus={example.focus} lang={lang} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * A rule card on the rule-wash surface (story E15-004): the title of the grammar point, the depth as a radio group,
 * the sections of the explanation at that depth, and the examples. The card is a region named by its title, an h3.
 * The names of the sections and of the examples are h4, and the headings inside a section are h5 or h6.
 */
export function RuleCard({ title, depth, onDepthChange, sections, examples, lang }: Components["RuleCard"]) {
  const titleId = useId();
  return (
    <section className="panel panel--rule-wash rule-card" aria-labelledby={titleId}>
      <h3 id={titleId} className="rule-card__title">
        <ContentText text={title} kind="label" lang={lang} role="content" />
      </h3>
      <RadioGroup label={message("rule_card.depth")} options={DEPTHS} value={depth} onChange={onDepthChange} />
      {sections.length === 0 ? (
        <p className="rule-card__note">
          <Text messageKey={"rule_card.no_explanation" as MessageKey} kind="sentence" />
        </p>
      ) : (
        sections.map((section) => <Section key={section.section} section={section} lang={lang} />)
      )}
      {examples.length > 0 && <Examples examples={examples} lang={lang} />}
    </section>
  );
}
