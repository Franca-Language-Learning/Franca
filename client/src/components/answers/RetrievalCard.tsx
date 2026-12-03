import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { Form, Input, Label, TextField as AriaTextField } from "react-aria-components";
import type { Components, ControlText, MessageKey, RetrievalCardProps } from "../../../../contracts/ui/components";
import { Button, useControlLabel } from "../controls";
import { answerAttributes } from "../controls/TextField";
import { EnMark, enMarkLabel, hasEnMark, SentenceEnglish, useEnglishLayer } from "../en-marks";
import { shownText, Text, useMessage } from "../messages";
import { HelpLadder } from "./HelpLadder";
import { PromptLine } from "./PromptLine";
import { VERDICT_WORDS } from "./TypedAnswer";
import "./answers.css";
import "./retrieval-card.css";

const CHECK: ControlText = { messageKey: "element.check" as MessageKey };
const message = (key: string): ControlText => ({ messageKey: key as MessageKey });

/** The name of the field and of the revealed answer: the word on a recall card, its English meaning on a recognition card. */
const ANSWER_NAMES = { recall: message("retrieval.word"), recognise: message("retrieval.meaning") } as const;

/**
 * The lang attribute of the answer. On a recall card the learner types the word in the course language. On a
 * recognition card the cue is the word, and the learner types what it means in English.
 */
function answerLang(direction: RetrievalCardProps["direction"], lang: string): string {
  return direction === "recall" ? lang : "en";
}

/**
 * The picture of the word, with its description as the alt text. A description in one language is the alt text in
 * that language, and the img has its lang. A recall card has the English description alone, because the
 * course-language one could name the word (decision record 0010). A picture with no description has an empty alt
 * text and no lang.
 *
 * A description in both languages is handled as a sentence of ContentText whose course-language text is the alt text.
 * The alt text stays in the course language, and the English is shown under the picture when its EN mark is pressed
 * or the header switch is on. A learner with a screen reader can then reach the English with the marks, as with other
 * course-language text.
 */
function Picture({ picture, lang }: { picture: NonNullable<RetrievalCardProps["picture"]>; lang: string }) {
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  const courseText = picture.alt?.tl ? picture.alt.tl : null;
  const english = picture.alt?.en ? picture.alt.en : null;
  if (courseText === null) {
    return <img className="retrieval-card__picture" src={picture.url} alt={english ?? ""} {...(english !== null && { lang: "en" })} />;
  }
  const image = <img className="retrieval-card__picture" src={picture.url} alt={courseText} lang={lang} />;
  if (english === null) return image;
  const withMark = hasEnMark(enMarkSetting, "content");
  return (
    <div className="retrieval-card__picture-block">
      {image}
      {withMark ? (
        <EnMark english={english} kind="sentence" isPressed={isPressed} onPressedChange={setPressed} label={enMarkLabel(courseText)} />
      ) : (
        showAllEnglish && <SentenceEnglish english={english} />
      )}
    </div>
  );
}

/** The recording of the revealed word, played with a button. The file is fetched when the learner presses it. */
function Listen({ audio }: { audio: NonNullable<NonNullable<RetrievalCardProps["answer"]>["audio"]> }) {
  const player = useRef<HTMLAudioElement>(null);
  const play = () => {
    const element = player.current;
    if (!element) return;
    element.currentTime = 0;
    // A browser that refuses to play gives a rejected promise, and an older browser gives no promise. The learner can
    // press the button again.
    Promise.resolve(element.play()).catch(() => {});
  };
  return (
    <div>
      <audio ref={player} src={audio.url} preload="none" />
      <Button label={message("retrieval.listen")} variant="outline" onPress={play} />
    </div>
  );
}

/**
 * What a screen reader announces: the verdict word after a check, with the revealed answer when there is one, or the
 * note about an empty field. The lesson player takes the verdict away while an answer is checked, so a second check
 * with the same result is announced again.
 */
function Announcement({ verdict, answer, answerName, answerLangTag, emptyNote }: { verdict: RetrievalCardProps["verdict"]; answer: RetrievalCardProps["answer"]; answerName: ControlText; answerLangTag: string; emptyNote: boolean }) {
  const { showAllEnglish } = useEnglishLayer();
  const verdictWord = shownText(useMessage(message(VERDICT_WORDS[verdict ?? "wrong"])), showAllEnglish);
  const name = shownText(useMessage(answerName), showAllEnglish);
  const empty = shownText(useMessage(message("typed.empty_one")), showAllEnglish);
  let content = null;
  if (emptyNote) {
    content = <span lang={empty.lang}>{empty.text}</span>;
  } else if (verdict) {
    content = (
      <>
        <span lang={verdictWord.lang}>{verdictWord.text}.</span>
        {answer && (
          <>
            {" "}
            <span lang={name.lang}>{name.text}:</span> <span lang={answerLangTag}>{answer.text}</span>
          </>
        )}
      </>
    );
  }
  return (
    <p role="status" className="visually-hidden">
      {content}
    </p>
  );
}

/**
 * A retrieval card for a new word (story E15-007). The learner recalls the word from the cue, and from the picture
 * when there is one, and types it. The answer is checked when the learner presses Enter or the Check button. An empty
 * answer is not sent: focus goes back to the field, with a note.
 *
 * The answer is not in the lesson (decision record 0010), so the word is revealed when it comes back with the result
 * of the check, after a right answer or after the answer rung. Then the field is read-only and the word is shown,
 * with a button for its recording when there is one. The verdict and the word are announced. When the learner
 * pressed Check, the button is gone after the reveal, so focus moves to the revealed word. There are no grade buttons,
 * because the grade is inferred by the server. The help ladder is under the card.
 */
export function RetrievalCard(props: Components["RetrievalCard"]) {
  const { direction, cue, picture, lang, value, onChange, onCheck, verdict, answer, ladder } = props;
  const cueId = useId();
  const field = useRef<HTMLInputElement>(null);
  const reveal = useRef<HTMLDivElement>(null);
  const [emptyNote, setEmptyNote] = useState(false);
  const answerName = ANSWER_NAMES[direction];
  const fieldLabel = useControlLabel(answerName);
  const revealLabel = useControlLabel(answerName);
  const revealNameId = useId();
  const answerLangTag = answerLang(direction, lang);
  const isRevealed = answer !== undefined;

  // When the word is revealed, the Check button is gone. Focus that was on it would be lost, so it moves to the word.
  useEffect(() => {
    if (isRevealed && (document.activeElement === document.body || document.activeElement === null)) reveal.current?.focus();
  }, [isRevealed]);

  const check = (event: FormEvent) => {
    event.preventDefault();
    if (isRevealed) return;
    if (!value.trim()) {
      setEmptyNote(true);
      field.current?.focus();
      return;
    }
    setEmptyNote(false);
    onCheck();
  };

  const isRight = verdict === "correct" || verdict === "almost";
  return (
    <Form className="retrieval-card" onSubmit={check} validationBehavior="aria">
      {picture && <Picture picture={picture} lang={lang} />}
      <p id={cueId} className="retrieval-card__cue">
        <PromptLine prompt={cue} lang={lang} kind="label" />
      </p>
      <AriaTextField
        className="field"
        value={value}
        onChange={(changed) => {
          setEmptyNote(false);
          onChange(changed);
        }}
        isReadOnly={isRevealed}
        aria-describedby={cueId}
      >
        <span className="field__label-row">
          <Label className="field__label">{fieldLabel.label}</Label>
          {fieldLabel.mark}
        </span>
        <Input ref={field} className="field__input retrieval-card__input" {...answerAttributes(answerLangTag)} />
      </AriaTextField>
      <Announcement verdict={verdict} answer={answer} answerName={answerName} answerLangTag={answerLangTag} emptyNote={emptyNote} />
      {emptyNote && (
        <p className="hint-strip">
          <Text {...message("typed.empty_one")} kind="sentence" />
        </p>
      )}
      {verdict && (
        <p className={isRight ? "verdict verdict--correct" : "verdict"}>
          <Text {...message(VERDICT_WORDS[verdict])} kind="label" />
        </p>
      )}
      {answer && (
        <div ref={reveal} role="group" aria-labelledby={revealNameId} tabIndex={-1} className="retrieval-card__reveal">
          <dl className="answer-terms">
            <div className="answer-terms__pair">
              <dt>
                <span id={revealNameId}>{revealLabel.label}</span>
                {revealLabel.mark}
              </dt>
              <dd>
                <span lang={answerLangTag} className="retrieval-card__word">
                  {answer.text}
                </span>
              </dd>
            </div>
          </dl>
          {answer.audio && <Listen audio={answer.audio} />}
        </div>
      )}
      {!isRevealed && (
        <div>
          <Button label={CHECK} variant="secondary" type="submit" />
        </div>
      )}
      <HelpLadder {...ladder} />
    </Form>
  );
}
