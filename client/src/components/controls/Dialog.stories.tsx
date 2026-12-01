import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import { Cluster, Stack } from "../layout";
import { Text } from "../messages";
import { inLanguage, storyText } from "../stories/languages";
import { Button } from "./Button";
import { Dialog } from "./Dialog";

/** An alert dialog that asks whether to stop the lesson. It is open when the story starts, and the Stop button opens it again. */
const meta = {
  title: "Library/Dialog",
  component: Dialog,
  args: { title: storyText("story.stop_title"), isOpen: true, onClose: fn(), role: "alertdialog", children: null },
  render: function Render(args) {
    const [isOpen, setOpen] = useState(args.isOpen);
    const close = () => setOpen(false);
    return (
      <>
        <Button label={storyText("story.stop")} variant="outline" onPress={() => setOpen(true)} />
        <Dialog {...args} isOpen={isOpen} onClose={close}>
          <Stack gap="m">
            <p>
              <Text {...storyText("story.stop_body")} kind="sentence" />
            </p>
            <Cluster gap="s">
              <Button label={storyText("story.continue")} variant="primary" onPress={close} />
              <Button label={storyText("story.stop")} variant="outline" onPress={close} />
            </Cluster>
          </Stack>
        </Dialog>
      </>
    );
  },
} satisfies Meta<typeof Dialog>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
