import { type ReactNode, useState } from "react";
import { I18nProvider } from "react-aria-components";
import { EnglishLayerProvider, EnglishSwitch } from "../en-marks";
import { MessagesProvider } from "../messages";
import { ENGLISH, STORY_LANGUAGES, type StoryLanguageName } from "./languages";
import "./story-frame.css";

/** The message key of the header switch's name. */
const SWITCH = "story.english_switch";

/**
 * The frame of a story (story E13-004): the catalogue of the story's language, the English layer with the header
 * switch, React Aria's locale, and the direction of the text. The browser tests' page of the library uses it too.
 */
export function StoryFrame({ language, children }: { language: StoryLanguageName; children: ReactNode }) {
  const setup = STORY_LANGUAGES[language];
  const [showAllEnglish, setShowAllEnglish] = useState<boolean>(setup.showAllEnglish);
  return (
    <I18nProvider locale={setup.locale}>
      <MessagesProvider catalogue={setup.catalogue}>
        <EnglishLayerProvider enMarkSetting="everywhere" showAllEnglish={showAllEnglish} onShowAllEnglishChange={setShowAllEnglish}>
          <div className="story-frame" dir={setup.dir}>
            <header className="story-frame__header">
              <EnglishSwitch name={{ tl: setup.catalogue.courseLanguage[SWITCH] ?? null, en: ENGLISH[SWITCH] }} lang={setup.catalogue.lang} />
            </header>
            <main className="story-frame__main">{children}</main>
          </div>
        </EnglishLayerProvider>
      </MessagesProvider>
    </I18nProvider>
  );
}
