import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import { inLanguage, storyText } from "../stories/languages";
import { Switch } from "./Switch";

/** A switch, on. */
const meta = {
  title: "Library/Switch",
  component: Switch,
  args: { label: storyText("story.captions"), isSelected: true, onChange: fn() },
  render: function Render(args) {
    const [isSelected, setSelected] = useState(args.isSelected);
    return <Switch {...args} isSelected={isSelected} onChange={setSelected} />;
  },
} satisfies Meta<typeof Switch>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
