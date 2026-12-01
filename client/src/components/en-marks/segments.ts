/** A piece of course-language text: a word with a word card (it has an item key), or the text between such words. */
export interface TextSegment {
  text: string;
  itemKey?: string;
}

/** A word's place in the text, in Unicode code points, as the API gives it (ContentTextProps.tappableWords). */
export interface WordRange {
  start: number;
  end: number;
  itemKey: string;
}

/**
 * Cuts text into segments at the word ranges. The ranges count Unicode code points, not UTF-16 units, so a character
 * outside the Basic Multilingual Plane counts as one. A range is left out when it is empty or goes past the end of the
 * text. A range that overlaps an earlier range is also left out. The words of a range that is left out are plain text.
 * Joined together, the segments are the text.
 */
export function splitAtWords(text: string, ranges: readonly WordRange[]): TextSegment[] {
  const codePoints = Array.from(text);
  const slice = (start: number, end: number) => codePoints.slice(start, end).join("");
  const usable = [...ranges]
    .filter((range) => range.start < range.end && range.end <= codePoints.length)
    .sort((first, second) => first.start - second.start);

  const segments: TextSegment[] = [];
  let position = 0;
  for (const range of usable) {
    if (range.start < position) continue;
    if (range.start > position) segments.push({ text: slice(position, range.start) });
    segments.push({ text: slice(range.start, range.end), itemKey: range.itemKey });
    position = range.end;
  }
  if (position < codePoints.length) segments.push({ text: slice(position, codePoints.length) });
  return segments;
}
