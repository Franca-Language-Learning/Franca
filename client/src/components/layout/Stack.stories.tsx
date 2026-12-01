import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "../controls";
import { Text } from "../messages";
import { inLanguage, storyText } from "../stories/languages";
import { Stack } from "./Layout";

/** A sentence and a button one above the other. */
const meta = {
  title: "Library/Stack",
  component: Stack,
  args: {
    gap: "m",
    children: [
      <p key="sentence">
        <Text {...storyText("story.sentence")} kind="sentence" role="content" />
      </p>,
      <Button key="button" label={storyText("story.continue")} variant="secondary" />,
    ],
  },
} satisfies Meta<typeof Stack>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
