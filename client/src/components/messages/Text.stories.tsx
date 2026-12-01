import type { Meta, StoryObj } from "@storybook/react-vite";
import { inLanguage, storyText } from "../stories/languages";
import { Text } from "./Text";

/** Interface text from a message key: a label, and a sentence with its English under it. */
const meta = {
  title: "Library/Text",
  component: Text,
  args: { ...storyText("story.sentence"), kind: "sentence" },
  render: (args) => (
    <>
      <p>
        <Text {...storyText("story.your_turn")} kind="label" />
      </p>
      <p>
        <Text {...args} />
      </p>
    </>
  ),
} satisfies Meta<typeof Text>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
