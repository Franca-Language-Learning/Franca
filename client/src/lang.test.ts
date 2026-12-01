import { describe, expect, it } from "vitest";
import { langTag } from "./lang";

describe("langTag", () => {
  it("gives a pack's language code back as a BCP 47 tag", () => {
    expect(langTag("nl")).toBe("nl");
  });

  it("writes the region of a variety code in capitals, as BCP 47 does", () => {
    expect(langTag("nl-be")).toBe("nl-BE");
  });

  it("turns the made-up fixture language into a private-use tag, with its variety", () => {
    expect(langTag("fx")).toBe("qaa-x-fx");
    expect(langTag("fx-north")).toBe("qaa-x-fx-north");
  });

  it("gives tags that are well formed", () => {
    for (const code of ["nl", "nl-be", "fx", "fx-north", "fa"]) {
      expect(Intl.getCanonicalLocales(langTag(code))).toEqual([langTag(code)]);
    }
  });

  it("refuses a code that is not a language code", () => {
    expect(() => langTag("not a code")).toThrow(RangeError);
  });
});
