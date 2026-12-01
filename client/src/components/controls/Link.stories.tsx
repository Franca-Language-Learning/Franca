import type { Meta, StoryObj } from "@storybook/react-vite";
import { Stack } from "../layout";
import { inLanguage, storyText } from "../stories/languages";
import { Link } from "./Link";

/** A link to a path in the app, and a link to an address outside it, which opens in a new tab. */
const meta = {
  title: "Library/Link",
  component: Link,
  args: { label: storyText("story.unit_overview"), to: "#unit-overview" },
  render: (args) => (
    <Stack gap="s">
      <Link {...args} />
      <Link label={storyText("story.source")} to="https://example.org/" isExternal />
    </Stack>
  ),
} satisfies Meta<typeof Link>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
