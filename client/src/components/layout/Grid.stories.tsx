import type { Meta, StoryObj } from "@storybook/react-vite";
import { Text } from "../messages";
import { inLanguage, storyText } from "../stories/languages";
import { Grid, Panel } from "./Layout";

/** Three panels in columns at least 12 rem wide, one column on a narrow screen. */
const meta = {
  title: "Library/Grid",
  component: Grid,
  args: {
    gap: "s",
    minColumn: "12rem",
    children: (["story.variety_nl", "story.variety_be", "story.variety_sr"] as const).map((key) => (
      <Panel key={key} surface="reference">
        <Text {...storyText(key)} kind="label" />
      </Panel>
    )),
  },
} satisfies Meta<typeof Grid>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
