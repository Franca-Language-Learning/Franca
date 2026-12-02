import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import type { RuleCardProps } from "../../../../contracts/ui/components";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { useCatalogue } from "../messages";
import { inLanguage, stretch } from "../stories/languages";
import { RuleCard } from "./RuleCard";

type Content = Pick<RuleCardProps, "title" | "sections" | "examples">;

// The rule-card text of the stories, written for them and not taken from a course source (decision record 0007). In
// the app it comes from getRuleCard in the API.
const DUTCH: Content = {
  title: { tl: "Niet of geen", en: "Niet or geen" },
  sections: [
    {
      section: "concept",
      bodyTlHtml: "<p>Je gebruikt <strong>geen</strong> voor een zelfstandig naamwoord zonder lidwoord of met <em>een</em>. In andere zinnen gebruik je <strong>niet</strong>.</p>",
      bodyEnHtml: "<p>You use <strong>geen</strong> before a noun with no article or with <em>een</em>. In other sentences you use <strong>niet</strong>.</p>",
    },
    {
      section: "how_it_works",
      bodyEnHtml: "<ol><li>Is there a noun with <em>een</em> or with no article? Use <strong>geen</strong>.</li><li>If not, use <strong>niet</strong>.</li></ol>",
    },
  ],
  examples: [
    { text: { tl: "Ik heb geen fiets.", en: "I don't have a bike." }, worked: true, focus: [7, 11] },
    { text: { tl: "Ik fiets niet.", en: "I am not cycling." }, worked: false, focus: [9, 13] },
  ],
};

const PERSIAN: Content = {
  title: { tl: "منفی کردن فعل", en: "Making a verb negative" },
  sections: [
    {
      section: "concept",
      bodyTlHtml: "<p>برای منفی کردن فعل، <strong>نـ</strong> را به اول آن اضافه کنید.</p>",
      bodyEnHtml: "<p>To make a verb negative, add <strong>na-</strong> to its start.</p>",
    },
  ],
  examples: [{ text: { tl: "من کتاب ندارم.", en: "I don't have a book." }, worked: true, focus: [8, 13] }],
};

/** The English text in the stretched pseudo-language, which is the course language of the stretched story. */
const STRETCHED: Content = {
  title: { tl: stretch("Making a sentence negative"), en: "Making a sentence negative" },
  sections: [
    {
      section: "concept",
      bodyTlHtml: ["<p>", stretch("Put the word for not after the verb."), "</p>"].join(""),
      bodyEnHtml: "<p>Put the word for not after the verb.</p>",
    },
  ],
  examples: [{ text: { tl: stretch("I am not cycling."), en: "I am not cycling." }, worked: true, focus: [5, 8] }],
};

/** The card in the story's language, with its depth kept in the story. */
function StoryRuleCard(props: RuleCardProps) {
  const { lang } = useCatalogue();
  const [depth, setDepth] = useState(props.depth);
  const content = lang === "fa" ? PERSIAN : lang === FIXTURE_LANG ? STRETCHED : DUTCH;
  return <RuleCard {...props} {...content} depth={depth} onDepthChange={setDepth} lang={lang} />;
}

/** A rule card at the full depth, with a section in the course language, a section in English and two examples. */
const meta = {
  title: "Lesson/RuleCard",
  component: RuleCard,
  args: {
    title: { tl: "", en: "" },
    depth: "full",
    onDepthChange: () => {},
    sections: [],
    examples: [],
    lang: "nl",
  },
  render: (args) => <StoryRuleCard {...args} />,
} satisfies Meta<typeof RuleCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
