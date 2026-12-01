import { useState } from "react";
import { Button } from "react-aria-components";
import type { Components, ContentTextProps } from "../../../../contracts/ui/components";
import { EnMark, SentenceEnglish } from "./EnMark";
import { hasEnMark, useEnglishLayer } from "./EnglishLayer";
import { splitAtWords, type TextSegment } from "./segments";
import { enMarkLabel } from "./text";
import "./en-marks.css";

/** The course-language text, with the words that have a word card as buttons when there is an onWordPress. */
function TargetText({ text, lang, tappableWords = [], onWordPress }: Pick<ContentTextProps, "lang" | "tappableWords" | "onWordPress"> & { text: string }) {
  const segments: TextSegment[] = onWordPress ? splitAtWords(text, tappableWords) : [{ text }];
  return (
    <span className="content-text__target" lang={lang}>
      {segments.map(({ text: piece, itemKey }, index) =>
        itemKey === undefined ? (
          piece
        ) : (
          <Button key={index} className="tappable-word" onPress={() => onWordPress?.(itemKey)}>
            {piece}
          </Button>
        ),
      )}
    </span>
  );
}

/**
 * Course-language text from the pack with its EN mark (story E13-003). For a label, the English is shown in place of
 * the label; for a sentence, under it. The English is shown when the mark is pressed or the header switch is on.
 *
 * The mark is left out when the pack has no English for the text, when the learner's setting is "nowhere", and when
 * the setting is "content_only" and the text is interface text. The header switch shows the English in each case
 * where there is English.
 */
export function ContentText({ text, kind, lang, role = "interface", enMark = "normal", tappableWords, onWordPress }: Components["ContentText"]) {
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  const english = text.en ? text.en : null;
  const withMark = english !== null && hasEnMark(enMarkSetting, role);
  const showsEnglish = english !== null && (showAllEnglish || (withMark && isPressed));
  const target = <TargetText text={text.tl} lang={lang} tappableWords={tappableWords} onWordPress={onWordPress} />;
  const mark = withMark && (
    <EnMark english={english} kind={kind} isPressed={isPressed} onPressedChange={setPressed} emphasis={enMark} label={enMarkLabel(text.tl)} />
  );

  if (kind === "label") {
    return (
      <span className="content-text content-text--label">
        {showsEnglish ? (
          <span className="content-text__english" lang="en">
            {english}
          </span>
        ) : (
          target
        )}
        {mark}
      </span>
    );
  }
  return (
    <span className="content-text content-text--sentence">
      {target}
      {mark || (showsEnglish && <SentenceEnglish english={english} />)}
    </span>
  );
}
