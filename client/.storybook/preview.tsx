// The decorator and parameters of the stories (story E13-004). A story names its language in the `language`
// parameter (inLanguage in src/components/stories/languages.ts), and the story is shown in the StoryFrame of that
// language. The axe check of the accessibility add-on fails a story that has a violation.
import type { Preview } from "@storybook/react-vite";
import { STORY_LANGUAGES, type StoryLanguageName } from "../src/components/stories/languages";
import { StoryFrame } from "../src/components/stories/StoryFrame";
import "../src/theme";

function isStoryLanguage(language: unknown): language is StoryLanguageName {
  return typeof language === "string" && Object.hasOwn(STORY_LANGUAGES, language);
}

const preview: Preview = {
  decorators: [
    (Story, { parameters }) => (
      <StoryFrame language={isStoryLanguage(parameters.language) ? parameters.language : "nl"}>
        <Story />
      </StoryFrame>
    ),
  ],
  parameters: {
    a11y: { test: "error" },
    layout: "fullscreen",
  },
};

export default preview;
