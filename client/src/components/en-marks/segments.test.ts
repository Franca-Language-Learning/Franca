import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { splitAtWords } from "./segments";

describe("splitAtWords", () => {
  it("cuts the text at the word ranges and gives each word its item key", () => {
    expect(splitAtWords("Fixture een huis.", [{ start: 8, end: 11, itemKey: "fx:een" }, { start: 12, end: 16, itemKey: "fx:huis" }])).toEqual([
      { text: "Fixture " },
      { text: "een", itemKey: "fx:een" },
      { text: " " },
      { text: "huis", itemKey: "fx:huis" },
      { text: "." },
    ]);
  });

  it("counts in Unicode code points, as the API does, so a character outside the BMP counts as one", () => {
    // U+1F3E0 is two UTF-16 units and one code point.
    expect(splitAtWords("\u{1F3E0} huis", [{ start: 2, end: 6, itemKey: "fx:huis" }])).toEqual([
      { text: "\u{1F3E0} " },
      { text: "huis", itemKey: "fx:huis" },
    ]);
  });

  it("leaves out ranges that overlap an earlier one, are empty or go past the end", () => {
    expect(
      splitAtWords("fx fx", [
        { start: 3, end: 9, itemKey: "past-the-end" },
        { start: 0, end: 2, itemKey: "first" },
        { start: 1, end: 3, itemKey: "overlaps" },
        { start: 2, end: 2, itemKey: "empty" },
      ]),
    ).toEqual([{ text: "fx", itemKey: "first" }, { text: " fx" }]);
  });

  it("gives the text back unchanged when the segments are joined, whatever the ranges", () => {
    const range = fc.record({ start: fc.nat({ max: 60 }), end: fc.nat({ max: 60 }), itemKey: fc.string({ maxLength: 4 }) });
    fc.assert(
      fc.property(fc.string({ unit: "grapheme", maxLength: 40, size: "max" }), fc.array(range, { maxLength: 8, size: "max" }), (text, ranges) => {
        const segments = splitAtWords(text, ranges);
        expect(segments.map((segment) => segment.text).join("")).toBe(text);
        expect(segments.every((segment) => segment.text.length > 0)).toBe(true);
      }),
    );
  });
});
