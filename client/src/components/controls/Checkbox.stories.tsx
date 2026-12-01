import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import { inLanguage, storyText } from "../stories/languages";
import { Checkbox } from "./Checkbox";

/** A checkbox, chosen. */
const meta = {
  title: "Library/Checkbox",
  component: Checkbox,
  args: { label: storyText("story.audio"), isSelected: true, onChange: fn() },
  render: function Render(args) {
    const [isSelected, setSelected] = useState(args.isSelected);
    return <Checkbox {...args} isSelected={isSelected} onChange={setSelected} />;
  },
} satisfies Meta<typeof Checkbox>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
