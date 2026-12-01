import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import type { EnMarkSetting } from "../../../../contracts/ui/components";

/**
 * What the EN marks on a screen share (story E13-003). There is the learner's EN mark setting and the state of the
 * header switch, which shows the English of every element. The marks also share one Tab stop.
 */
export interface EnglishLayer {
  enMarkSetting: EnMarkSetting;
  showAllEnglish: boolean;
  onShowAllEnglishChange: (showAllEnglish: boolean) => void;
  /** null outside an EnglishLayerProvider, where each mark is a Tab stop of its own. */
  marks: MarkRoving | null;
}

/**
 * The marks on a screen are one Tab stop (round 5 of the interface design). The learner moves between them with the
 * arrow keys, Home and End, and Tab goes back to the mark that had focus last. Faded marks are not in this list.
 */
export interface MarkRoving {
  /** Adds a mark to the list and returns the function that takes it out again. */
  register: (mark: HTMLElement) => () => void;
  /** The mark that Tab goes to: the one that had focus last, or the first on the screen. */
  tabStop: HTMLElement | null;
  /** Called when a mark gets focus, by the keyboard or the pointer. */
  focused: (mark: HTMLElement) => void;
  /** Moves focus from a mark to another one in the list, in the order of the page. */
  move: (from: HTMLElement, to: "previous" | "next" | "first" | "last") => void;
}

const OUTSIDE_A_PROVIDER: EnglishLayer = {
  enMarkSetting: "everywhere",
  showAllEnglish: false,
  onShowAllEnglishChange: () => {},
  marks: null,
};

const EnglishLayerContext = createContext<EnglishLayer>(OUTSIDE_A_PROVIDER);

export function useEnglishLayer(): EnglishLayer {
  return useContext(EnglishLayerContext);
}

export interface EnglishLayerProviderProps {
  /** The learner's EN mark setting (Preferences.enMarks in the API). */
  enMarkSetting: EnMarkSetting;
  /** The header switch (Preferences.englishSwitch in the API). */
  showAllEnglish: boolean;
  onShowAllEnglishChange: (showAllEnglish: boolean) => void;
  children: ReactNode;
}

function inPageOrder(marks: readonly HTMLElement[]): HTMLElement[] {
  return [...marks].sort((first, second) => (first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
}

/** The provider of the English layer for the EN marks and the header switch inside it. */
export function EnglishLayerProvider({ enMarkSetting, showAllEnglish, onShowAllEnglishChange, children }: EnglishLayerProviderProps) {
  const [registered, setRegistered] = useState<readonly HTMLElement[]>([]);
  const [lastFocused, setLastFocused] = useState<HTMLElement | null>(null);

  const register = useCallback((mark: HTMLElement) => {
    setRegistered((marks) => [...marks, mark]);
    return () => setRegistered((marks) => marks.filter((other) => other !== mark));
  }, []);

  const marks = useMemo((): MarkRoving => {
    const ordered = inPageOrder(registered);
    const tabStop = lastFocused && ordered.includes(lastFocused) ? lastFocused : (ordered[0] ?? null);
    return {
      register,
      tabStop,
      focused: (mark) => setLastFocused(mark),
      move: (from, to) => {
        const index = ordered.indexOf(from);
        const target = { previous: ordered[index - 1], next: ordered[index + 1], first: ordered[0], last: ordered.at(-1) }[to];
        target?.focus();
      },
    };
  }, [registered, lastFocused, register]);

  const layer = useMemo(
    () => ({ enMarkSetting, showAllEnglish, onShowAllEnglishChange, marks }),
    [enMarkSetting, showAllEnglish, onShowAllEnglishChange, marks],
  );
  return <EnglishLayerContext value={layer}>{children}</EnglishLayerContext>;
}

/** Whether a piece of text has an EN mark, from the learner's setting and whether the text is lesson content. */
export function hasEnMark(setting: EnMarkSetting, role: "content" | "interface"): boolean {
  return setting === "everywhere" || (setting === "content_only" && role === "content");
}
