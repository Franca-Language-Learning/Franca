import type { Meta, StoryObj } from "@storybook/react-vite";
import type { StepNavItem } from "../../../../contracts/ui/components";
import { inLanguage, storyText } from "../stories/languages";
import { StepNav } from "./StepNav";

/** The steps of a lesson with two done, one current and one to do. The step names are faded, as on every lesson screen. */
const STORY_STEPS: readonly StepNavItem[] = [
  { step: "input", state: "done", label: storyText("element.step_input", "faded") },
  { step: "notice", state: "done", label: storyText("element.step_notice", "faded") },
  { step: "practise", state: "current", label: storyText("element.step_practise", "faded") },
  { step: "your-turn", state: "to-do", label: storyText("element.step_your_turn", "faded") },
];

const meta = {
  title: "Lesson/StepNav",
  component: StepNav,
  args: { steps: STORY_STEPS, onSelect: () => {} },
} satisfies Meta<typeof StepNav>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
