import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import type { ChoiceActivityOption, ChoiceActivityProps, HelpRung } from "../../../../contracts/ui/components";
import { useCatalogue } from "../messages";
import { ENGLISH, inLanguage, type StoryKey } from "../stories/languages";
import { ChoiceActivity } from "./ChoiceActivity";

/** The instruction, the options and the hint in the story's language. In the app they come from the lesson and the API. */
function StoryActivity(props: ChoiceActivityProps) {
  const { lang, courseLanguage } = useCatalogue();
  const text = (key: StoryKey) => ({ en: ENGLISH[key], tl: courseLanguage[key] ?? ENGLISH[key] });
  const [selected, setSelected] = useState<number[]>([1]);
  const [rung, setRung] = useState<0 | HelpRung>(1);
  const options: ChoiceActivityOption[] = (["story.sentence", "story.house_small", "story.houses_big"] as const).map((key, no) => ({
    no,
    text: text(key),
    ...(no === 1 && selected.includes(1) && { result: { correct: false, feedback: text("story.small_house_feedback") } }),
  }));
  return (
    <ChoiceActivity
      {...props}
      prompt={text("story.choose_sentence")}
      lang={lang}
      options={options}
      selected={selected}
      onChange={setSelected}
      verdict={selected.includes(1) ? props.verdict : null}
      ladder={{ ...props.ladder, rung, onOpen: setRung, hint: text("story.hint") }}
    />
  );
}

/** A choice after a wrong check, with the feedback on the chosen option and the hint open. */
const meta = {
  title: "Lesson/ChoiceActivity",
  component: ChoiceActivity,
  args: {
    options: [],
    multiple: false,
    lang: "",
    selected: [],
    onChange: fn(),
    onCheck: fn(),
    verdict: "wrong",
    ladder: { rung: 1, available: [1, 2, 3], onOpen: fn() },
  },
  render: (args) => <StoryActivity {...args} />,
} satisfies Meta<typeof ChoiceActivity>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
