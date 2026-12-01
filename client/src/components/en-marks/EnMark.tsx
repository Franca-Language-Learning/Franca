import { useLayoutEffect, useState } from "react";
import { ToggleButton, type ToggleButtonProps } from "react-aria-components";
import type { Components } from "../../../../contracts/ui/components";
import { useEnglishLayer } from "./EnglishLayer";
import { englishText } from "./text";

/** The keys that move focus between the marks, for text written left to right. */
const MOVES = { ArrowLeft: "previous", ArrowUp: "previous", ArrowRight: "next", ArrowDown: "next", Home: "first", End: "last" } as const;

function isRightToLeft(element: Element): boolean {
  return element.closest("[dir]")?.getAttribute("dir") === "rtl";
}

/** The move for a key press, or undefined. With Alt, Ctrl, Meta or Shift the key is left to the browser (Alt+Left is Back). */
function moveFor(event: Pick<KeyboardEvent, "key" | "altKey" | "ctrlKey" | "metaKey" | "shiftKey">, element: Element) {
  const { key } = event;
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || !Object.hasOwn(MOVES, key)) return undefined;
  const move = MOVES[key as keyof typeof MOVES];
  if (!isRightToLeft(element) || (key !== "ArrowLeft" && key !== "ArrowRight")) return move;
  return move === "previous" ? "next" : "previous";
}

/**
 * The small EN control beside a piece of course-language text (story E13-003). It is a toggle button from React Aria
 * Components, with "EN" as its visible text and aria-pressed for its state.
 *
 * For a sentence, the mark shows the English under the sentence itself, after the mark in the reading order. For a
 * label, the text that the mark belongs to shows the English in place of the label (ContentText does this).
 *
 * While the header switch is on, the mark is pressed and cannot be pressed. Inside an EnglishLayerProvider, the marks
 * that have the normal emphasis are one Tab stop. A faded mark is out of the Tab order and can be pressed with the
 * pointer.
 */
export function EnMark({ english, kind, isPressed, onPressedChange, emphasis = "normal", label }: Components["EnMark"]) {
  const { showAllEnglish, marks } = useEnglishLayer();
  const [element, setElement] = useState<HTMLButtonElement | null>(null);
  /** The screen's one Tab stop for the marks, or null for a faded mark and for a mark outside a provider. */
  const roving = emphasis === "normal" ? marks : null;
  const register = roving?.register;

  useLayoutEffect(() => {
    if (!element || !register) return undefined;
    return register(element);
  }, [element, register]);

  const onKeyDown: ToggleButtonProps["onKeyDown"] = (event) => {
    const move = element && moveFor(event, element);
    if (!roving || !element || !move) return;
    event.preventDefault();
    roving.move(element, move);
  };

  const shown = isPressed || showAllEnglish;
  return (
    <>
      <ToggleButton
        ref={setElement}
        className={emphasis === "faded" ? "en-mark en-mark--faded" : "en-mark"}
        aria-label={englishText(label)}
        isSelected={shown}
        isDisabled={showAllEnglish}
        onChange={onPressedChange}
        excludeFromTabOrder={emphasis === "faded" || (roving !== null && roving.tabStop !== element)}
        onFocus={() => element && roving?.focused(element)}
        onKeyDown={onKeyDown}
      >
        EN
      </ToggleButton>
      {kind === "sentence" && shown && <SentenceEnglish english={english} />}
    </>
  );
}

/** The English of a sentence, on its own line under it. */
export function SentenceEnglish({ english }: { english: string }) {
  return (
    <span className="sentence-english" lang="en">
      {english}
    </span>
  );
}
