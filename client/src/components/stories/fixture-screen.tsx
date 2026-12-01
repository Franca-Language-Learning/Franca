// The catalogue and the wrapper of the control tests: interface text in the made-up fixture language with its English.
import { type ReactNode, useState } from "react";
import type { ControlText, EnMarkSetting, MessageKey } from "../../../../contracts/ui/components";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { type MessageCatalogue, MessagesProvider } from "../messages";

export const CATALOGUE: MessageCatalogue = {
  lang: FIXTURE_LANG,
  courseLanguage: {
    "fx.check": "Fixture nakijken",
    "fx.answer": "Fixture antwoord",
    "fx.answer_note": "Fixture typ het woord.",
    "fx.answer_missing": "Fixture typ iets.",
    "fx.depth": "Fixture uitleg",
    "fx.short": "Fixture kort",
    "fx.full": "Fixture lang",
    "fx.full_note": "Fixture met voorbeelden",
    "fx.audio": "Fixture geluid",
    "fx.parts": "Fixture delen",
    "fx.text": "Fixture tekst",
    "fx.words": "Fixture woorden",
    "fx.stop_title": "Fixture stoppen?",
    "fx.word_card": "Fixture woordkaart",
    "fx.source": "Fixture bron",
  },
  english: {
    "fx.check": "Check",
    "fx.answer": "Your answer",
    "fx.answer_note": "Type the word.",
    "fx.answer_missing": "Type something.",
    "fx.depth": "Explanation",
    "fx.short": "Short",
    "fx.full": "Full",
    "fx.full_note": "With examples",
    "fx.audio": "Sound",
    "fx.parts": "Parts",
    "fx.text": "Text",
    "fx.words": "Words",
    "fx.stop_title": "Stop?",
    "fx.word_card": "Word card",
    "fx.source": "Source",
    "fx.english_only": "Only in English",
  },
};

/** A control text for a key of the catalogue above. */
export const text = (key: string, enMark?: ControlText["enMark"]): ControlText => ({ messageKey: key as MessageKey, enMark });

/** The catalogue, with an English layer whose header switch is in the test's hands through `showAllEnglish`. */
export function Screen({ children, showAllEnglish = false, enMarkSetting = "everywhere" }: { children: ReactNode; showAllEnglish?: boolean; enMarkSetting?: EnMarkSetting }) {
  const [shown, setShown] = useState(showAllEnglish);
  return (
    <MessagesProvider catalogue={CATALOGUE}>
      <EnglishLayerProvider enMarkSetting={enMarkSetting} showAllEnglish={shown} onShowAllEnglishChange={setShown}>
        {children}
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}
