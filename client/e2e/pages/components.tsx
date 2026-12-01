// A page for the browser tests with React Aria components that the client's screens do not use yet, built and served
// under the security headers of infra/caddy/Caddyfile (vite.config.ts in this folder). The number field clears React
// Aria's live announcer each time its value changes while it has focus. The EN marks (story E13-003) are shown with
// text in the made-up fixture language, with the design tokens of src/theme.
import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { Group, Input, Label, NumberField } from "react-aria-components";
import { ContentText, EnglishLayerProvider, EnglishSwitch } from "../../src/components/en-marks";
import { FIXTURE_LANG } from "../../src/testing/fixture-language";
import "../../src/theme";

/** The page: the header switch in the header, and the EN mark examples and the number field in the main region. */
function ComponentsPage() {
  const [showAllEnglish, setShowAllEnglish] = useState(false);
  return (
    <EnglishLayerProvider enMarkSetting="everywhere" showAllEnglish={showAllEnglish} onShowAllEnglishChange={setShowAllEnglish}>
      <header>
        <EnglishSwitch name={{ tl: "Fixture alles Engels", en: "English for everything" }} lang={FIXTURE_LANG} />
      </header>
      <main>
        <h1>Components</h1>
        <section aria-labelledby="en-marks">
          <h2 id="en-marks">EN marks</h2>
          <p>
            <ContentText text={{ tl: "Fixture label", en: "Fixture label in English" }} kind="label" lang={FIXTURE_LANG} role="content" />
          </p>
          <p>
            <ContentText text={{ tl: "Fixture menu", en: "Fixture menu in English" }} kind="label" lang={FIXTURE_LANG} enMark="faded" />
          </p>
          <p>
            <ContentText
              text={{ tl: "Fixture zin met een fixturewoordsamenstellingzonderspaties.", en: "Fixture sentence in English." }}
              kind="sentence"
              lang={FIXTURE_LANG}
              role="content"
            />
          </p>
          <p>
            <ContentText
              text={{ tl: "Fixture derde zin.", en: "Fixture third sentence in English." }}
              kind="sentence"
              lang={FIXTURE_LANG}
              role="content"
              tappableWords={[{ start: 14, end: 17, itemKey: "fx:zin" }]}
              onWordPress={() => {}}
            />
          </p>
        </section>
        <NumberField defaultValue={0}>
          <Label>Number</Label>
          <Group>
            <Input />
          </Group>
        </NumberField>
      </main>
    </EnglishLayerProvider>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no element with id root");
createRoot(root).render(
  <StrictMode>
    <ComponentsPage />
  </StrictMode>,
);
