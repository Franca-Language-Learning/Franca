// @vitest-environment node
// The design tokens in tokens.css: contrast in both themes, the names agreed in the component contract, and the
// font weights of the design language.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { type ContrastPair, findContrastFailures, readColourTokens } from "../testing/contrast";
import { feedback, languageColour, space, surface, underline } from "./tokens";

// Read from disk, because Vitest turns CSS imports into empty modules.
const tokensCss = readFileSync(new URL("./tokens.css", import.meta.url), "utf8");
const baseCss = readFileSync(new URL("./base.css", import.meta.url), "utf8");

/** WCAG 2.2 AA: 4.5:1 for text (1.4.3), 3:1 for lines and the parts of controls (1.4.11). */
const TEXT = 4.5;
const LINE = 3;

/** The backgrounds that text and lines are put on. */
const BACKGROUNDS = ["--surface-paper", "--surface-your-turn", "--surface-rule-wash", "--surface-hint"];

/** The colours that are used for text. */
const TEXT_COLOURS = [
  "--color-ink",
  "--color-muted",
  "--color-word",
  "--color-rule-text",
  "--color-sound",
  "--color-english",
];

/** The colours that are used for lines: outline buttons and fields, the ochre edges and underline, the focus ring. */
const LINE_COLOURS = ["--color-line", "--color-rule", "--focus-ring-color"];

/** Colour tokens that are not put on the backgrounds above. Paper is a background, and on-ink is checked on ink. */
const NOT_ON_BACKGROUNDS = ["--color-paper", "--color-on-ink"];

/** Surfaces that are not in BACKGROUNDS because they have the same colour as one that is. */
const SAME_AS_A_BACKGROUND = { "--surface-reference": "--surface-paper" };

const REQUIRED: ContrastPair[] = [
  ...TEXT_COLOURS.flatMap((foreground) => BACKGROUNDS.map((background) => ({ foreground, background, minimum: TEXT }))),
  ...LINE_COLOURS.flatMap((foreground) => BACKGROUNDS.map((background) => ({ foreground, background, minimum: LINE }))),
  // The label of the primary button is paper on ink.
  { foreground: "--color-on-ink", background: "--color-ink", minimum: TEXT },
];

/** The colour tokens of a style sheet that are in none of the lists above. */
function unlistedColourTokens(css: string): string[] {
  const listed = new Set([
    ...BACKGROUNDS,
    ...TEXT_COLOURS,
    ...LINE_COLOURS,
    ...NOT_ON_BACKGROUNDS,
    ...Object.keys(SAME_AS_A_BACKGROUND),
  ]);
  return [...readColourTokens(css).keys()].filter((name) => !listed.has(name));
}

describe("contrast of the colour tokens", () => {
  it("reaches WCAG 2.2 AA for each text and line colour on each background, in the light and the dark theme", () => {
    expect(findContrastFailures(readColourTokens(tokensCss), REQUIRED)).toEqual([]);
  });

  it("has each colour token in one of the lists above, so that a new colour is not left out of the contrast check", () => {
    expect(unlistedColourTokens(tokensCss)).toEqual([]);
  });

  it("fails the list check when a colour token is added to tokens.css and not to a list", () => {
    const added = tokensCss.replace("--color-line:", "--color-english-faded: light-dark(#B4B7C0, #4A4D55);\n  --color-line:");
    expect(unlistedColourTokens(added)).toEqual(["--color-english-faded"]);
  });

  it("gives the surfaces outside BACKGROUNDS the colour of a surface that is checked", () => {
    const tokens = readColourTokens(tokensCss);
    for (const [surfaceName, sameAs] of Object.entries(SAME_AS_A_BACKGROUND)) {
      expect(tokens.get(surfaceName), surfaceName).toEqual(tokens.get(sameAs));
    }
  });

  it("raises muted text, English and the line colour to ink when more contrast is asked for", () => {
    const block = /@media \(prefers-contrast: more\) \{\s*:root \{([^}]*)\}/.exec(tokensCss)?.[1] ?? "";
    const declarations = [...block.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)].map(([, name, value]) => `${name}: ${value}`);
    expect(declarations).toEqual([
      "--color-muted: var(--color-ink)",
      "--color-english: var(--color-ink)",
      "--color-line: var(--color-ink)",
    ]);
  });

  it("fails when a token is changed to a colour below its ratio", () => {
    // The line colour is 3:1 on paper, which is too low for text.
    const lowered = tokensCss.replace(/--color-muted: light-dark\(#[0-9A-F]{6},/, "--color-muted: light-dark(#8A8277,");
    expect(lowered).not.toBe(tokensCss);

    const failures = findContrastFailures(readColourTokens(lowered), REQUIRED);

    expect(failures).toContain("--color-muted on --surface-paper in the light theme is 3.57:1, below 4.5:1");
  });

  it("keeps the values given in the design language", () => {
    const tokens = readColourTokens(tokensCss);
    expect(tokens.get("--color-word")?.light).toBe("#2546A8");
    expect(tokens.get("--color-rule")?.light).toBe("#A86F00");
    expect(tokens.get("--color-rule-text")?.light).toBe("#835800");
    expect(tokens.get("--color-sound")?.light).toBe("#B83A22");
    expect(tokens.get("--color-english")?.light).toBe("#5A5F6E");
    expect(tokens.get("--color-muted")).toEqual({ light: "#6E685F", dark: "#9F988D" });
    expect(tokens.get("--color-line")).toEqual({ light: "#8A8277", dark: "#7A7368" });
    expect(tokens.get("--surface-your-turn")?.light).toBe("#F1EDE4");
    expect(tokens.get("--surface-rule-wash")?.light).toBe("#F7EEDB");
    expect(tokens.get("--surface-hint")?.light).toBe("#FFFFFF");
  });

  it("has no colour for errors, because a wrong answer is not shown in red", () => {
    expect([...definedProperties(tokensCss)].filter((name) => /error|danger|invalid|wrong/.test(name))).toEqual([]);
  });
});

/** The custom properties that tokens.css defines. */
function definedProperties(css: string): Set<string> {
  return new Set([...css.matchAll(/(--[\w-]+)\s*:/g)].map((match) => match[1]!));
}

/** The custom properties named in var() references in a value. */
function referencedProperties(value: string): string[] {
  return [...value.matchAll(/var\((--[\w-]+)\)/g)].map((match) => match[1]!);
}

describe("the tokens named in the component contract", () => {
  const defined = definedProperties(tokensCss);
  const maps = { space, surface, languageColour, underline, feedback };

  for (const [mapName, map] of Object.entries(maps)) {
    it(`has a custom property in tokens.css for each ${mapName} name`, () => {
      for (const [name, value] of Object.entries(map as Record<string, string | Record<string, string>>)) {
        const references = typeof value === "string" ? [value] : Object.values(value);
        for (const reference of references.flatMap(referencedProperties)) {
          expect(defined, `${mapName}.${name} uses ${reference}`).toContain(reference);
        }
      }
    });
  }

  it("lists the names of the contract's types, so a name added there fails the type check here", () => {
    expect(Object.keys(space)).toEqual(["3xs", "2xs", "xs", "s", "m", "l", "xl", "2xl"]);
    expect(Object.keys(surface)).toEqual(["paper", "your-turn", "rule-wash", "reference"]);
    expect(Object.keys(languageColour)).toEqual(["word", "rule", "sound", "english"]);
    expect(Object.keys(underline)).toEqual(["link", "tappable-word", "grammar-focus", "sound-to-watch", "corrected"]);
    expect(Object.keys(feedback)).toEqual(["correct", "hint"]);
  });
});

describe("the theme style sheets", () => {
  it("define each colour token for both themes with light-dark() or as another token", () => {
    const colourDeclarations = [...tokensCss.matchAll(/(--(?:color|surface)-[\w-]+)\s*:\s*([^;]+);/g)];
    expect(colourDeclarations.length).toBeGreaterThan(10);
    for (const [, name, value] of colourDeclarations) {
      if (name!.endsWith("-edge")) continue;
      expect(value, name).toMatch(/^(light-dark\(#[0-9A-F]{6}, #[0-9A-F]{6}\)|var\(--[\w-]+\))$/);
    }
  });

  it("use the weights 400, 500 and 600 only", () => {
    const weights = [...`${tokensCss}\n${baseCss}`.matchAll(/font-weight[\w-]*\s*:\s*([^;]+);/g)].map((match) => match[1]!.trim());
    expect(weights.length).toBeGreaterThan(0);
    for (const weight of weights) {
      expect(["400", "500", "600", "var(--font-weight-regular)", "var(--font-weight-medium)", "var(--font-weight-verdict)"]).toContain(weight);
    }
  });

  it("refer to defined tokens only", () => {
    const defined = definedProperties(tokensCss);
    for (const reference of referencedProperties(`${tokensCss}\n${baseCss}`)) {
      expect(defined, reference).toContain(reference);
    }
  });

  it("give sizes and spaces in rem and clamp(), with no fixed pixel sizes for text or spacing", () => {
    const sizes = [...tokensCss.matchAll(/(--(?:space|text)-[\w-]+)\s*:\s*([^;]+);/g)];
    expect(sizes.length).toBe(13);
    for (const [, name, value] of sizes) {
      expect(value, name).toMatch(/^clamp\([\d.]+rem, [\d.]+rem \+ [\d.]+vw, [\d.]+rem\)$/);
    }
  });
});
