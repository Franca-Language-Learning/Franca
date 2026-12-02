import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import type { RuleCardProps, RuleCardSection } from "../../../../contracts/ui/components";
import { getRuleCard, type RuleCard as RuleCardData } from "../../api/client";
import { Text } from "../../components/messages";
import { RuleCard } from "../../components/rule-card";
import { retryLostConnections } from "./retry";
import { pageText } from "./text";

type Depth = RuleCardProps["depth"];

/** The order of the sections in the template of a rule card. The server sends them in this order as well. */
const SECTION_ORDER: readonly RuleCardSection["section"][] = ["concept", "elements", "how_it_works", "variations", "exceptions", "common_errors", "contrast_and_varieties"];

/** The sections at one depth, in template order, with the HTML fields. The Markdown fields are deprecated and are not used. */
export function sectionsAt(card: RuleCardData, depth: Depth): RuleCardSection[] {
  return card.explanations
    .filter((explanation) => explanation.depth === depth)
    .sort((first, second) => SECTION_ORDER.indexOf(first.section) - SECTION_ORDER.indexOf(second.section))
    .map(({ section, bodyEnHtml, bodyTlHtml }) => ({ section, bodyEnHtml, ...(bodyTlHtml !== null && { bodyTlHtml }) }));
}

/** The examples of the card's rules, in the order of the rules. */
export function examplesOf(card: RuleCardData): RuleCardProps["examples"] {
  return card.rules.flatMap((rule) =>
    rule.examples.map((example) => ({
      text: { tl: example.tl, ...(example.en && { en: example.en }) },
      worked: example.worked,
      ...(example.focus && { focus: [example.focus[0], example.focus[1]] as [number, number] }),
    })),
  );
}

/**
 * The card with the depth the learner has chosen on it. It opens at the depth from the API (RuleCard.defaultDepth),
 * which is the depth saved for the learner's course, and full when there is none. The API has all three depths, so a
 * change of depth needs no request. The change is not saved: that belongs to the settings screen (story E16-005).
 */
function LoadedRuleCard({ card, lang }: { card: RuleCardData; lang: string }) {
  const [depth, setDepth] = useState<Depth>(card.defaultDepth);
  return (
    <RuleCard
      title={{ tl: card.grammar.label.tl, en: card.grammar.label.en }}
      depth={depth}
      onDepthChange={setDepth}
      sections={sectionsAt(card, depth)}
      examples={examplesOf(card)}
      lang={lang}
    />
  );
}

export interface RuleCardActivityProps {
  /** The course language from the address, such as fx, for the API. */
  language: string;
  grammarKey: string;
  /** The lang attribute of the course language. */
  lang: string;
  /** The activity's heading while there is no card. The card's title is the heading once the card is there. */
  heading: ReactNode;
  /** The activity's instruction, when it has one. It comes after the heading, and before the card. */
  instruction?: ReactNode;
  /** True when the card is opened in a dialog from the help ladder. The line shown when the card cannot be loaded then
   * says that the learner can close it, and not that they can go on to the next activity. */
  inDialog?: boolean;
}

/** The line shown when the card cannot be loaded, in the lesson or in the help ladder's dialog. */
function notLoadedKey(inDialog: boolean) {
  return inDialog ? "lesson.rule_card_not_loaded_in_dialog" : "lesson.rule_card_not_loaded";
}

/**
 * The rule card of a grammar point, read with getRuleCard (story E15-004). While the card is on its way, and when it
 * cannot be loaded, there is the activity's heading, its instruction and a line that says so, in the order of the
 * placeholder, and the learner can go on to the next activity. Once the card is there, the instruction is before it.
 */
export function RuleCardActivity({ language, grammarKey, lang, heading, instruction, inDialog = false }: RuleCardActivityProps) {
  const card = useQuery({
    queryKey: ["rule-card", language, grammarKey],
    queryFn: ({ signal }) => getRuleCard(language, grammarKey, signal),
    retry: retryLostConnections,
  });
  if (card.isSuccess)
    return (
      <>
        {instruction}
        <LoadedRuleCard card={card.data} lang={lang} />
      </>
    );
  return (
    <>
      {heading}
      {instruction}
      <p role="status" className="activity__note">
        <Text {...pageText(card.isError ? notLoadedKey(inDialog) : "lesson.rule_card_loading")} kind="sentence" />
      </p>
    </>
  );
}
