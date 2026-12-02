import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import type { HelpRung, TypedAnswerProps } from "../../../../contracts/ui/components";
import { useCatalogue } from "../messages";
import { ENGLISH, inLanguage, type StoryKey } from "../stories/languages";
import { TypedAnswer } from "./TypedAnswer";

/** The sentence, the hint and the remark in the story's language. In the app they come from the lesson and the API. */
function StoryAnswer(props: TypedAnswerProps) {
  const { lang, courseLanguage } = useCatalogue();
  const text = (key: StoryKey) => courseLanguage[key] ?? ENGLISH[key];
  const [values, setValues] = useState<Record<number, string>>({ 0: `${text("story.big")}e` });
  const [rung, setRung] = useState<0 | HelpRung>(1);
  return (
    <TypedAnswer
      {...props}
      lang={lang}
      segments={[{ text: text("story.house_is") }, { slot: 0 }, { text: text("story.full_stop") }]}
      sentenceEnglish={ENGLISH["story.sentence"]}
      values={values}
      onChange={(slot, value) => setValues((before) => ({ ...before, [slot]: value }))}
      remarks={[{ slot: 0, message: { en: ENGLISH["story.remark"], tl: text("story.remark") }, span: [Array.from(text("story.big")).length, Array.from(values[0] ?? "").length] }]}
      ladders={{ 0: { rung, available: [1, 2, 3], onOpen: setRung, hint: { en: ENGLISH["story.hint"], tl: text("story.hint") } } }}
    />
  );
}

/** A typed answer after a wrong check, with the checker's remark and the hint open. */
const meta = {
  title: "Lesson/TypedAnswer",
  component: TypedAnswer,
  args: {
    segments: [],
    lang: "",
    values: {},
    onChange: fn(),
    onCheck: fn(),
    isChecking: false,
    verdict: "wrong",
    remarks: [],
    ladders: {},
  },
  render: (args) => <StoryAnswer {...args} />,
} satisfies Meta<typeof TypedAnswer>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
