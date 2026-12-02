import type { Meta, StoryObj } from "@storybook/react-vite";
import { fn } from "storybook/test";
import { ActivityText, useStoryContent } from "../stories/activity-text";
import { inLanguage } from "../stories/languages";
import { HelpLadder } from "./HelpLadder";

/** The ladder in the story's language with each rung open: the hint, a step answered wrongly, and the answer. */
function StoryLadder(props: Parameters<typeof HelpLadder>[0]) {
  const text = useStoryContent();
  return (
    <HelpLadder
      {...props}
      hint={text.hint}
      steps={[
        {
          key: "story:rule:size#size-1",
          question: text.question,
          outcomes: text.outcomes.map((answer, index) => ({ no: index + 1, answer })),
          expectedOutcomeNo: 1,
          chosenOutcomeNo: 2,
        },
      ]}
      answer={{ text: text.answer, alsoAccepted: [], note: { en: text.note } }}
    />
  );
}

const meta = {
  title: "Lesson/HelpLadder",
  component: HelpLadder,
  args: { rung: 3, available: [1, 2, 3], onOpen: fn(), onChooseOutcome: fn(), onOpenRuleCard: fn() },
  render: (args) => (
    <ActivityText>
      <StoryLadder {...args} />
    </ActivityText>
  ),
} satisfies Meta<typeof HelpLadder>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
