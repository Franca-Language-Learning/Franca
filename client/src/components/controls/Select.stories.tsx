import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import { inLanguage, storyText } from "../stories/languages";
import { Select } from "./Select";

const VARIETIES = [
  { value: "nl", label: storyText("story.variety_nl") },
  { value: "be", label: storyText("story.variety_be") },
  { value: "sr", label: storyText("story.variety_sr") },
];

/** The variety of a language, from a list. */
const meta = {
  title: "Library/Select",
  component: Select,
  args: { label: storyText("story.variety"), options: VARIETIES, value: "be", onChange: fn() },
  render: function Render(args) {
    const [value, setValue] = useState(args.value);
    return <Select {...args} value={value} onChange={setValue} />;
  },
} satisfies Meta<typeof Select>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
