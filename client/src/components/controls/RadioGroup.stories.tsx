import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import { inLanguage, storyText } from "../stories/languages";
import { RadioGroup } from "./RadioGroup";

const DEPTHS = [
  { value: "short", label: storyText("story.depth_short") },
  { value: "full", label: storyText("story.depth_full"), description: storyText("story.depth_full_note") },
  { value: "technical", label: storyText("story.depth_technical") },
];

/** The depth of a rule explanation, with full chosen. */
const meta = {
  title: "Library/RadioGroup",
  component: RadioGroup,
  args: { label: storyText("story.depth"), options: DEPTHS, value: "full", onChange: fn() },
  render: function Render(args) {
    const [value, setValue] = useState(args.value);
    return <RadioGroup {...args} value={value} onChange={setValue} />;
  },
} satisfies Meta<typeof RadioGroup>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
