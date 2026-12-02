import { type FormEvent, useId, useRef, useState } from "react";
import { Form, Input, TextField as AriaTextField } from "react-aria-components";
import type { AnswerRemark, AnswerSegment, Components, ControlText, MessageKey, TypedAnswerProps } from "../../../../contracts/ui/components";
import { Button } from "../controls";
import { answerAttributes } from "../controls/TextField";
import { ContentText, EnMark, enMarkLabel, hasEnMark, useEnglishLayer } from "../en-marks";
import { SentenceEnglish } from "../en-marks/EnMark";
import { shownText, Text, useCatalogue, useMessage } from "../messages";
import { EnglishFirst } from "./EnglishFirst";
import { HelpLadder } from "./HelpLadder";
import "./answers.css";

const CHECK: ControlText = { messageKey: "element.check" as MessageKey };
const VERDICT_WORDS = { correct: "typed.correct", almost: "typed.almost", wrong: "typed.wrong" } as const;
/** The gap is shown as an ellipsis in the sentence that a screen reader reads with each field and in its EN mark. */
const GAP = "…";

const message = (key: string, values?: ControlText["values"]): ControlText => ({ messageKey: key as MessageKey, values });

function gapsOf(segments: readonly AnswerSegment[]): number[] {
  return segments.flatMap((segment) => ("slot" in segment ? [segment.slot] : []));
}

/** The sentence with an ellipsis for each gap. */
function sentenceWithGaps(segments: readonly AnswerSegment[]): string {
  return segments.map((segment) => ("slot" in segment ? GAP : segment.text)).join("");
}

/** The prompt of the exercise: in the course language with its EN mark, or in English when the pack has no other. */
function Prompt({ prompt, lang }: { prompt: NonNullable<TypedAnswerProps["prompt"]>; lang: string }) {
  if (prompt.tl !== null) {
    return <ContentText text={{ tl: prompt.tl, ...(prompt.en !== null && { en: prompt.en }) }} kind="sentence" lang={lang} role="content" />;
  }
  return <span lang="en">{prompt.en}</span>;
}

/** The EN mark of the whole sentence, after it. The sentence holds fields, so it cannot be a ContentText. */
function SentenceMark({ sentence, english }: { sentence: string; english: string }) {
  const { enMarkSetting, showAllEnglish } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  if (hasEnMark(enMarkSetting, "content")) {
    return <EnMark english={english} kind="sentence" isPressed={isPressed} onPressedChange={setPressed} label={enMarkLabel(sentence)} />;
  }
  return showAllEnglish ? <SentenceEnglish english={english} /> : null;
}

interface GapProps {
  slot: number;
  /** The number of gaps in the sentence. One gap is named "Your answer", and several are named by their number. */
  count: number;
  lang: string;
  value: string;
  onChange: (value: string) => void;
  isReadOnly: boolean;
  describedBy: string;
  inputRef: (element: HTMLInputElement | null) => void;
}

/** A gap of the sentence: a text field from React Aria Components, in the line of the sentence, with a hidden name. */
function Gap({ slot, count, lang, value, onChange, isReadOnly, describedBy, inputRef }: GapProps) {
  const nameId = useId();
  const name = useMessage(count === 1 ? message("typed.answer") : message("typed.gap", { number: slot + 1 }));
  const shown = shownText(name, useEnglishLayer().showAllEnglish);
  return (
    <>
      <span id={nameId} lang={shown.lang} className="visually-hidden">
        {shown.text}
      </span>
      <AriaTextField className="typed-answer__gap" value={value} onChange={onChange} isReadOnly={isReadOnly} aria-labelledby={nameId} aria-describedby={describedBy}>
        <Input ref={inputRef} className="typed-answer__input" {...answerAttributes(lang)} />
      </AriaTextField>
    </>
  );
}

/** The learner's answer in a gap with the part that a remark is about underlined. The span is in Unicode code points. */
function AnswerWithSpan({ text, span, lang }: { text: string; span: [number, number]; lang: string }) {
  const points = Array.from(text);
  const [start, end] = span;
  return (
    <span lang={lang} className="typed-answer__remarked">
      {points.slice(0, start).join("")}
      <span className="typed-answer__span">{points.slice(start, end).join("")}</span>
      {points.slice(end).join("")}
    </span>
  );
}

function Remarks({ remarks, values, lang }: { remarks: readonly AnswerRemark[]; values: TypedAnswerProps["values"]; lang: string }) {
  const nameId = useId();
  const name = shownText(useMessage(message("typed.remarks")), useEnglishLayer().showAllEnglish);
  return (
    <>
      <span id={nameId} lang={name.lang} hidden>
        {name.text}
      </span>
      <ul className="typed-answer__remarks" aria-labelledby={nameId}>
        {remarks.map((remark, index) => {
          const answered = values[remark.slot];
          return (
            <li key={index} className="hint-strip">
              {remark.span && answered !== undefined && <AnswerWithSpan text={answered} span={remark.span} lang={lang} />}
              <EnglishFirst text={remark.message} />
            </li>
          );
        })}
      </ul>
    </>
  );
}

function Expected({ expected, count, lang }: { expected: NonNullable<TypedAnswerProps["expected"]>; count: number; lang: string }) {
  const entries = Object.entries(expected).sort(([first], [second]) => Number(first) - Number(second));
  if (entries.length === 0) return null;
  return (
    <dl className="answer-terms">
      {entries.map(([slot, text]) => (
        <div key={slot} className="answer-terms__pair">
          <dt>
            <Text {...(count === 1 ? message("typed.expected") : message("typed.expected_gap", { number: Number(slot) + 1 }))} kind="label" />
          </dt>
          <dd>
            <span lang={lang}>{text}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * What a screen reader announces: the verdict word and the remarks after a check, or the note about empty gaps. The
 * region is empty while a check is on its way, so a second check with the same result is announced again.
 */
function Announcement({ verdict, remarks, emptyNote, isChecking }: { verdict: TypedAnswerProps["verdict"]; remarks: readonly AnswerRemark[]; emptyNote: string | null; isChecking: boolean }) {
  const { lang } = useCatalogue();
  const { showAllEnglish } = useEnglishLayer();
  const verdictWord = useMessage(message(VERDICT_WORDS[verdict ?? "wrong"]));
  const emptyMessage = useMessage(message(emptyNote ?? "typed.empty_one"));
  const shown = (text: { tl: string | null; en: string; lang: string }) => shownText(text, showAllEnglish);
  let content = null;
  if (emptyNote) {
    const note = shown(emptyMessage);
    content = <span lang={note.lang}>{note.text}</span>;
  } else if (verdict && !isChecking) {
    const word = shown(verdictWord);
    content = (
      <>
        <span lang={word.lang}>{word.text}.</span>
        {remarks.map((remark, index) => {
          const text = shown({ tl: remark.message.tl ?? null, en: remark.message.en, lang });
          return (
            <span key={index} lang={text.lang}>
              {" "}
              {text.text}
            </span>
          );
        })}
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
 * A typed answer with the help ladder (story E15-005). Each gap is a text field in the line of the sentence, in the
 * course language with no spell check. The learner presses Enter in a gap, or the Check button, to check the answer.
 * An answer with an empty gap is not sent: focus moves to the first empty gap, and there is a note about the gaps.
 *
 * After a check, a right answer has an ink tick and the verdict word, and the gaps are read-only. A wrong answer has
 * the verdict word and the checker's remarks as hint strips, as there is no error colour. The verdict and the remarks
 * are announced in a status region. The help ladder of each gap is under the Check button.
 */
export function TypedAnswer(props: Components["TypedAnswer"]) {
  const { prompt, segments, sentenceEnglish, lang, values, onChange, onCheck, isChecking, verdict, expected, remarks, ladders } = props;
  const sentenceId = useId();
  const fields = useRef(new Map<number, HTMLInputElement>());
  const [emptyNote, setEmptyNote] = useState<string | null>(null);
  const gaps = gapsOf(segments);
  const sentence = sentenceWithGaps(segments);
  const isRight = verdict === "correct" || verdict === "almost";

  const check = (event: FormEvent) => {
    event.preventDefault();
    if (isChecking || isRight) return;
    const empty = gaps.find((slot) => !(values[slot] ?? "").trim());
    if (empty !== undefined) {
      setEmptyNote(gaps.length === 1 ? "typed.empty_one" : "typed.empty_many");
      fields.current.get(empty)?.focus();
      return;
    }
    setEmptyNote(null);
    onCheck();
  };

  return (
    <Form className="typed-answer" onSubmit={check} validationBehavior="aria">
      {prompt && (prompt.tl !== null || prompt.en !== null) && (
        <p className="typed-answer__prompt">
          <Prompt prompt={prompt} lang={lang} />
        </p>
      )}
      <div id={sentenceId} lang={lang} hidden>
        {sentence}
      </div>
      <p className="typed-answer__sentence">
        {segments.map((segment, index) =>
          "slot" in segment ? (
            <Gap
              key={`gap-${segment.slot}`}
              slot={segment.slot}
              count={gaps.length}
              lang={lang}
              value={values[segment.slot] ?? ""}
              onChange={(value) => {
                setEmptyNote(null);
                onChange(segment.slot, value);
              }}
              isReadOnly={isRight}
              describedBy={sentenceId}
              inputRef={(element) => {
                if (element) fields.current.set(segment.slot, element);
                else fields.current.delete(segment.slot);
              }}
            />
          ) : (
            <span key={index} lang={lang}>
              {segment.text}
            </span>
          ),
        )}
        {sentenceEnglish && <SentenceMark sentence={sentence} english={sentenceEnglish} />}
      </p>
      <Announcement verdict={verdict} remarks={remarks} emptyNote={emptyNote} isChecking={isChecking} />
      {emptyNote && (
        <p className="hint-strip">
          <Text {...message(emptyNote)} kind="sentence" />
        </p>
      )}
      {verdict && !isChecking && (
        <div className="typed-answer__result">
          <p className={isRight ? "verdict verdict--correct" : "verdict"}>
            <Text {...message(VERDICT_WORDS[verdict])} kind="label" />
          </p>
          {isRight && expected && <Expected expected={expected} count={gaps.length} lang={lang} />}
          {remarks.length > 0 && <Remarks remarks={remarks} values={values} lang={lang} />}
        </div>
      )}
      {!isRight && (
        <div>
          <Button label={CHECK} variant="secondary" type="submit" isDisabled={isChecking} />
        </div>
      )}
      {gaps.map((slot) => {
        const ladder = ladders[slot];
        if (!ladder) return null;
        return gaps.length === 1 ? <HelpLadder key={slot} {...ladder} /> : <GapHelp key={slot} slot={slot} ladder={ladder} />;
      })}
    </Form>
  );
}

/** The help ladder of one gap, in a group named after the gap, when the sentence has several gaps. */
function GapHelp({ slot, ladder }: { slot: number; ladder: TypedAnswerProps["ladders"][number] }) {
  const nameId = useId();
  const name = shownText(useMessage(message("help.for_gap", { number: slot + 1 })), useEnglishLayer().showAllEnglish);
  return (
    <div role="group" aria-labelledby={nameId} className="typed-answer__gap-help">
      <span id={nameId} lang={name.lang} hidden>
        {name.text}
      </span>
      <HelpLadder {...ladder} />
    </div>
  );
}
