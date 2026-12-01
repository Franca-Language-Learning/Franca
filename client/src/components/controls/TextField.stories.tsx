import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import type { TextFieldProps } from "../../../../contracts/ui/components";
import { Stack } from "../layout";
import { inLanguage, storyText } from "../stories/languages";
import { TextField } from "./TextField";

/** A field with the value in the story's own state. */
function Field(props: TextFieldProps) {
  const [value, setValue] = useState(props.value);
  return <TextField {...props} value={value} onChange={setValue} />;
}

/** An answer field in the course language with a description, and a form field with an error message. */
const meta = {
  title: "Library/TextField",
  component: TextField,
  args: { label: storyText("story.answer"), description: storyText("story.answer_note"), purpose: "answer", value: "", onChange: fn() },
  render: (args) => (
    <Stack gap="m">
      <Field {...args} />
      <Field label={storyText("story.name")} errorMessage={storyText("story.name_missing")} purpose="form" value="" onChange={args.onChange} isRequired />
    </Stack>
  ),
} satisfies Meta<typeof TextField>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
