import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import { Text } from "../messages";
import { inLanguage, storyText } from "../stories/languages";
import { Tabs } from "./Tabs";

const TABS = [
  { id: "text", label: storyText("story.tab_text"), panel: <Text {...storyText("story.sentence")} kind="sentence" role="content" /> },
  { id: "words", label: storyText("story.tab_words"), panel: <Text {...storyText("story.word")} kind="label" role="content" /> },
  { id: "rule", label: storyText("story.tab_rule"), panel: <Text {...storyText("story.depth_full_note")} kind="label" /> },
];

/** Three tabs, with the first one selected. */
const meta = {
  title: "Library/Tabs",
  component: Tabs,
  args: { label: storyText("story.parts"), tabs: TABS, selected: "text", onSelect: fn() },
  render: function Render(args) {
    const [selected, setSelected] = useState(args.selected);
    return <Tabs {...args} selected={selected} onSelect={setSelected} />;
  },
} satisfies Meta<typeof Tabs>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
