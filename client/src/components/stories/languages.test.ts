import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { ENGLISH, STORY_LANGUAGES, stretch } from "./languages";

describe("the languages of the stories", () => {
  it("have course-language text for each English message", () => {
    for (const language of ["nl", "stretched", "rtl"] as const) {
      expect(Object.keys(STORY_LANGUAGES[language].catalogue.courseLanguage).sort()).toEqual(Object.keys(ENGLISH).sort());
    }
  });

  it("stretch text by at least 40%, as the layout rules of the component contract ask", () => {
    fc.assert(
      fc.property(fc.string({ minLength: 1, maxLength: 200, size: "max" }), (text) => {
        expect([...stretch(text)].length).toBeGreaterThanOrEqual(Math.ceil([...text].length * 1.4));
      }),
    );
  });

  it("keep the placeholders of a message when it is stretched", () => {
    expect(stretch("Hello {name}")).toContain("{name}");
  });

  it("put Persian from right to left, with a locale that React Aria reads as right to left", () => {
    expect(STORY_LANGUAGES.rtl.dir).toBe("rtl");
    expect(STORY_LANGUAGES.rtl.catalogue.lang).toBe("fa");
    expect(new Intl.Locale(STORY_LANGUAGES.rtl.locale).language).toBe("fa");
  });
});
