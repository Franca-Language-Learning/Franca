import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { fn } from "storybook/test";
import type { HelpRung, RetrievalCardProps } from "../../../../contracts/ui/components";
import { useCatalogue } from "../messages";
import { ENGLISH, inLanguage, type StoryKey } from "../stories/languages";
// With ?no-inline the picture is built as a file. Inlined, it would be a data: URI, and those are blocked by the
// Content-Security-Policy.
import housePicture from "../stories/story-house.svg?no-inline";
import { RetrievalCard } from "./RetrievalCard";

/**
 * The cue, the word and the hint in the story's language. In the app they come from the lesson and the result of the
 * check. The picture is an SVG drawn for the stories, with its description in English, as on a recall card (decision
 * record 0010). The repository has no sound files, so the recording has a link to a file that is not there. The file
 * is fetched when Listen is pressed.
 */
function StoryCard(props: RetrievalCardProps) {
  const { lang, courseLanguage } = useCatalogue();
  const text = (key: StoryKey) => courseLanguage[key] ?? ENGLISH[key];
  const [value, setValue] = useState(text("story.word"));
  const [rung, setRung] = useState<0 | HelpRung>(1);
  return (
    <RetrievalCard
      {...props}
      cue={{ tl: null, en: ENGLISH["story.word"] }}
      picture={{ url: housePicture, mime: "image/svg+xml", alt: { tl: null, en: "A drawing of a small house with a red roof." } }}
      lang={lang}
      value={value}
      onChange={setValue}
      answer={{ text: text("story.word"), audio: { url: "/story-word.ogg", mime: "audio/ogg" } }}
      ladder={{ rung, available: [1, 3], onOpen: setRung, hint: { en: ENGLISH["story.hint"], tl: text("story.hint") } }}
    />
  );
}

/** A recall card with a picture, after a right answer, with the word revealed, its recording and the hint open. */
const meta = {
  title: "Lesson/RetrievalCard",
  component: RetrievalCard,
  args: {
    direction: "recall",
    cue: { tl: null, en: null },
    lang: "",
    value: "",
    onChange: fn(),
    onCheck: fn(),
    verdict: "correct",
    ladder: { rung: 0, available: [], onOpen: fn() },
  },
  render: (args) => <StoryCard {...args} />,
} satisfies Meta<typeof RetrievalCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Dutch: Story = inLanguage("nl");
export const English: Story = inLanguage("en");
export const Stretched: Story = inLanguage("stretched");
export const RightToLeft: Story = inLanguage("rtl");
