import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import type { ChoiceActivityOption } from "../../../../contracts/ui/components";
import { useCatalogue } from "../messages";
import { ActivityText, useStoryContent } from "../stories/activity-text";
import { inLanguage } from "../stories/languages";
import { ChoiceActivity } from "./ChoiceActivity";

/** The activity in the story's language: the second option was chosen and checked, and the hint is open. */
function StoryActivity(props: Parameters<typeof ChoiceActivity>[0]) {
  const text = useStoryContent();
  const { lang } = useCatalogue();
  const [selected, setSelected] = useState<number[]>(props.selected as number[]);
  const options: ChoiceActivityOption[] = text.options.map((option, no) => ({
    no,
    text: option,
    ...(no === 1 && selected.includes(1) && { result: { correct: false, feedback: { en: "This sentence is about a small house." } } }),
  }));
  return (
    <ChoiceActivity
      {...props}
      prompt={text.prompt}
      lang={lang}
      options={options}
      selected={selected}
      onChange={setSelected}
      verdict={selected.includes(1) ? props.verdict : null}
      ladder={{ ...props.ladder, hint: text.hint }}
    />
  );
}

const meta = {
  title: "Lesson/ChoiceActivity",
  component: ChoiceActivity,
  args: {
    options: [],
    multiple: false,
    lang: "nl",
    selected: [1],
    onChange: fn(),
    onCheck: fn(),
    verdict: "wrong",
    ladder: { rung: 1, available: [1, 2, 3], onOpen: fn() },
  },
  render: (args) => (
    <ActivityText>
      <StoryActivity {...args} />
    </ActivityText>
  ),
} satisfies Meta<typeof ChoiceActivity>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
