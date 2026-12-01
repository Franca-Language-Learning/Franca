import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button, TextField } from "../controls";
import { Text } from "../messages";
import { inLanguage, storyText } from "../stories/languages";
import { Panel, Stack } from "./Layout";

/** The four surfaces: the your-turn surface with an answer field and the primary button, and the other three. */
const meta = {
  title: "Library/Panel",
  component: Panel,
  args: { surface: "your-turn", label: storyText("story.your_turn"), children: null },
  render: (args) => (
    <Stack gap="m">
      <Panel {...args}>
        <Stack gap="s">
          <TextField label={storyText("story.answer")} purpose="answer" value="" onChange={() => {}} />
          <Button label={storyText("story.check")} variant="primary" />
        </Stack>
      </Panel>
      <Panel surface="paper">
        <Text {...storyText("story.sentence")} kind="sentence" role="content" />
      </Panel>
      <Panel surface="rule-wash" label={storyText("story.tab_rule")}>
        <Text {...storyText("story.depth_full_note")} kind="label" />
      </Panel>
      <Panel surface="reference">
        <Text {...storyText("story.source")} kind="label" />
      </Panel>
    </Stack>
  ),
} satisfies Meta<typeof Panel>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
