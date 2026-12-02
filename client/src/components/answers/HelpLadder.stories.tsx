import type { Meta, StoryObj } from "@storybook/react-vite";
import { fn } from "storybook/test";
import type { HelpLadderProps } from "../../../../contracts/ui/components";
import { useCatalogue } from "../messages";
import { ENGLISH, inLanguage, type StoryKey } from "../stories/languages";
import { HelpLadder } from "./HelpLadder";

/** The hint, the step and the answer in the story's language. In the app they come from getHelp in the API. */
function StoryLadder(props: HelpLadderProps) {
  const { courseLanguage } = useCatalogue();
  const text = (key: StoryKey) => ({ en: ENGLISH[key], tl: courseLanguage[key] ?? ENGLISH[key] });
  return (
    <HelpLadder
      {...props}
      hint={text("story.hint")}
      steps={[
        {
          key: "fx:grammar:fixture-rule#one",
          question: text("story.step_question"),
          outcomes: [
            { no: 1, answer: text("story.yes") },
            { no: 2, answer: text("story.no") },
          ],
          expectedOutcomeNo: 1,
          chosenOutcomeNo: 2,
        },
      ]}
      answer={{ text: text("story.big").tl, alsoAccepted: [] }}
    />
  );
}

/** The ladder with its three rungs open, after a wrong choice in the step by step rung. */
const meta = {
  title: "Lesson/HelpLadder",
  component: HelpLadder,
  args: { rung: 3, available: [1, 2, 3], onOpen: fn(), onChooseOutcome: fn() },
  render: (args) => <StoryLadder {...args} />,
} satisfies Meta<typeof HelpLadder>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
