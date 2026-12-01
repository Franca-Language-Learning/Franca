// A page for the browser tests with the stories of the component library (story E13-004), built and served under the
// security headers of infra/caddy/Caddyfile (vite.config.ts in this folder). The page shows the story of each
// component in one language, from ?language= (nl, en, stretched or rtl; nl when there is none), in one StoryFrame.
// The Dialog story starts closed here, so that the rest of the page can be checked.
import { composeStories } from "@storybook/react-vite";
import { type ComponentType, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { STORY_LANGUAGES, type StoryLanguageName } from "../../src/components/stories/languages";
import { StoryFrame } from "../../src/components/stories/StoryFrame";
import "../../src/theme";

type StoryModule = Parameters<typeof composeStories>[0];
const modules = import.meta.glob<StoryModule>("../../src/components/**/*.stories.tsx", { eager: true });

function languageFromAddress(): StoryLanguageName {
  const language = new URLSearchParams(window.location.search).get("language") ?? "nl";
  if (!Object.hasOwn(STORY_LANGUAGES, language)) throw new Error(`There is no story language ${language}`);
  return language as StoryLanguageName;
}

/** The component's name from the path of its story file. */
function componentName(path: string): string {
  return path.slice(path.lastIndexOf("/") + 1, -".stories.tsx".length);
}

function LibraryPage({ language }: { language: StoryLanguageName }) {
  const { storyName } = STORY_LANGUAGES[language];
  return (
    <StoryFrame language={language}>
      <h1>Component library</h1>
      {Object.entries(modules).map(([path, module]) => {
        const name = componentName(path);
        // No project annotations, so the stories are not wrapped in a StoryFrame of their own.
        const Story = (composeStories(module, {}) as Record<string, ComponentType<{ isOpen?: boolean }>>)[storyName];
        if (!Story) throw new Error(`${path} has no story ${storyName}`);
        return (
          <section key={path} aria-labelledby={`component-${name}`} data-component={name}>
            <h2 id={`component-${name}`}>{name}</h2>
            <Story {...(name === "Dialog" && { isOpen: false })} />
          </section>
        );
      })}
    </StoryFrame>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("library.html has no element with id root");
createRoot(root).render(
  <StrictMode>
    <LibraryPage language={languageFromAddress()} />
  </StrictMode>,
);
