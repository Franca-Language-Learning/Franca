import type { Meta, StoryObj } from "@storybook/react-vite";
import type { StepNavItem } from "../../../../contracts/ui/components";
import { Text, useCatalogue } from "../messages";
import { ENGLISH, inLanguage, storyText } from "../stories/languages";
import { LessonPlayer } from "./LessonPlayer";

const STEPS: readonly StepNavItem[] = [
  { step: "input", state: "done", label: storyText("element.step_input", "faded") },
  { step: "notice", state: "done", label: storyText("element.step_notice", "faded") },
  { step: "practise", state: "current", label: storyText("element.step_practise", "faded") },
  { step: "your-turn", state: "to-do", label: storyText("element.step_your_turn", "faded") },
];

/** The lesson's title in the story's language. In the app it comes from the lesson in the API. */
function StoryPlayer(props: Parameters<typeof LessonPlayer>[0]) {
  const { courseLanguage } = useCatalogue();
  const title = { tl: courseLanguage["story.lesson_title"] ?? ENGLISH["story.lesson_title"], en: ENGLISH["story.lesson_title"] };
  return <LessonPlayer {...props} title={title} />;
}

/** The player at the third of six activities, in the practise step, with a sentence as the activity. */
const meta = {
  title: "Lesson/LessonPlayer",
  component: LessonPlayer,
  args: {
    title: { tl: "", en: "" },
    steps: STEPS,
    activity: { index: 3, count: 6 },
    mode: "learn",
    onSelectStep: () => {},
    onStop: () => {},
    onContinue: () => {},
    canContinue: true,
    children: <Text {...storyText("story.sentence")} kind="sentence" role="content" />,
  },
  render: (args) => <StoryPlayer {...args} />,
} satisfies Meta<typeof LessonPlayer>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
