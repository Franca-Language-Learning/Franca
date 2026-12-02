// The Storybook stories of the component library (story E13-004), run as tests with an axe check. Each story is
// rendered with the decorators of .storybook/preview.tsx, so it has the language of its story: Dutch, English (the
// header switch on), the stretched pseudo-language, or Persian from right to left.
import { composeStories, setProjectAnnotations } from "@storybook/react-vite";
import { render } from "@testing-library/react";
import type { ComponentType } from "react";
import { describe, expect, it } from "vitest";
import type { Components } from "../../../../contracts/ui/components";
import preview from "../../../.storybook/preview";
import { expectNoAxeViolations } from "../../testing/axe";
import { STORY_LANGUAGES } from "./languages";

setProjectAnnotations(preview);

type StoryModule = Parameters<typeof composeStories>[0];
const modules = import.meta.glob<StoryModule>("../**/*.stories.tsx", { eager: true });

/** The components of the library, by their names in the contract. The M1 screens are built from them. */
const LIBRARY: readonly (keyof Components)[] = [
  "Text",
  "Button",
  "Link",
  "TextField",
  "RadioGroup",
  "Select",
  "Checkbox",
  "Switch",
  "Tabs",
  "Dialog",
  "Popover",
  "Stack",
  "Cluster",
  "Grid",
  "Panel",
  "LessonPlayer",
  "StepNav",
  "RuleCard",
  "TypedAnswer",
  "ChoiceActivity",
  "RetrievalCard",
  "HelpLadder",
];

describe("the component library in Storybook", () => {
  it.each(LIBRARY)("has a story file for %s with a story in each of the four languages", (component) => {
    const path = Object.keys(modules).find((file) => file.endsWith(`/${component}.stories.tsx`));
    expect(path, `${component}.stories.tsx`).toBeDefined();
    const stories = composeStories(modules[path!]!) as Record<string, { parameters: { language?: unknown } }>;
    for (const [language, { storyName }] of Object.entries(STORY_LANGUAGES)) {
      expect(stories[storyName], `${component} ${storyName}`).toBeDefined();
      expect(stories[storyName]!.parameters.language, `the language of ${component} ${storyName}`).toBe(language);
    }
  });
});

for (const [path, module] of Object.entries(modules)) {
  describe(path, () => {
    for (const [name, Story] of Object.entries(composeStories(module) as Record<string, ComponentType>)) {
      it(`${name} passes the accessibility check`, async () => {
        render(<Story />);
        expect(document.querySelector(".story-frame__main")).not.toBeEmptyDOMElement();
        await expectNoAxeViolations(document.body);
      });
    }
  });
}
