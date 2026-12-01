import type { Meta, StoryObj } from "@storybook/react-vite";
import { Cluster } from "../layout";
import { inLanguage, storyText } from "../stories/languages";
import { Button } from "./Button";

/** The four variants of the button, and a disabled button. */
const meta = {
  title: "Library/Button",
  component: Button,
  args: { label: storyText("story.check"), variant: "primary" },
  render: (args) => (
    <Cluster gap="s">
      <Button {...args} />
      <Button label={storyText("story.continue")} variant="secondary" />
      <Button label={storyText("story.stop")} variant="outline" />
      <Button label={storyText("story.more", "faded")} variant="quiet" />
      <Button label={storyText("story.continue")} variant="outline" isDisabled />
    </Cluster>
  ),
} satisfies Meta<typeof Button>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
