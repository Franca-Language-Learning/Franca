import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button as AriaButton } from "react-aria-components";
import { Text, useMessage } from "../messages";
import { inLanguage, storyText } from "../stories/languages";
import { Popover } from "./Popover";

/** A word as a trigger, with the dotted underline of a word that has a word card. */
function Word() {
  const { tl, en, lang } = useMessage(storyText("story.word"));
  return (
    <AriaButton className="tappable-word" aria-haspopup="dialog">
      <span lang={tl === null ? "en" : lang}>{tl ?? en}</span>
    </AriaButton>
  );
}

/** A word card in a popover, opened by pressing the word. */
const meta = {
  title: "Library/Popover",
  component: Popover,
  args: { label: storyText("story.word_card"), trigger: <Word />, children: <Text {...storyText("story.sentence")} kind="sentence" role="content" /> },
} satisfies Meta<typeof Popover>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
