import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "../controls";
import { inLanguage, storyText } from "../stories/languages";
import { Cluster } from "./Layout";

/** Buttons side by side, wrapping onto a new line on a narrow screen. */
const meta = {
  title: "Library/Cluster",
  component: Cluster,
  args: {
    gap: "s",
    justify: "space-between",
    children: [
      <Button key="stop" label={storyText("story.stop")} variant="quiet" />,
      <Button key="continue" label={storyText("story.continue")} variant="secondary" />,
    ],
  },
} satisfies Meta<typeof Cluster>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
