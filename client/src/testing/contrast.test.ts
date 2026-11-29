import { describe, expect, it } from "vitest";
import { contrastRatio, findContrastFailures, readColourTokens } from "./contrast";

describe("contrastRatio", () => {
  it("gives 21:1 for black on white and 1:1 for a colour on itself", () => {
    expect(contrastRatio("#000000", "#FFFFFF")).toBeCloseTo(21, 5);
    expect(contrastRatio("#2546A8", "#2546A8")).toBeCloseTo(1, 5);
  });

  it("gives the same ratio whichever colour is the foreground", () => {
    expect(contrastRatio("#6E685F", "#F1EDE4")).toBeCloseTo(contrastRatio("#F1EDE4", "#6E685F"), 10);
  });

  it("matches the ratios in the design notes for the muted text colour", () => {
    expect(contrastRatio("#6E685F", "#F1EDE4")).toBeCloseTo(4.72, 2);
    expect(contrastRatio("#767676", "#FFFFFF")).toBeCloseTo(4.54, 2);
  });

  it("accepts lower-case hex", () => {
    expect(contrastRatio("#ffffff", "#000000")).toBeCloseTo(21, 5);
  });

  it("refuses a colour that is not six-digit hex", () => {
    expect(() => contrastRatio("red", "#FFFFFF")).toThrow(/red/);
    expect(() => contrastRatio("#FFF", "#FFFFFF")).toThrow(/#FFF/);
  });
});

describe("readColourTokens", () => {
  it("reads light-dark() values and follows var() references", () => {
    const tokens = readColourTokens(`
      :root {
        --color-paper: light-dark(#FAF8F3, #1A1917);
        --surface-paper: var(--color-paper);
        --space-s: clamp(1rem, 0.95rem + 0.2vw, 1.125rem);
      }
    `);

    expect(tokens.get("--color-paper")).toEqual({ light: "#FAF8F3", dark: "#1A1917" });
    expect(tokens.get("--surface-paper")).toEqual({ light: "#FAF8F3", dark: "#1A1917" });
    expect(tokens.has("--space-s")).toBe(false);
  });

  it("reads the first declaration of a token and leaves out later ones, such as those in a media query", () => {
    const tokens = readColourTokens(`
      :root { --color-ink: light-dark(#1F1C18, #ECE8E1); --color-muted: light-dark(#6E685F, #9F988D); }
      @media (prefers-contrast: more) { :root { --color-muted: var(--color-ink); } }
    `);

    expect(tokens.get("--color-muted")).toEqual({ light: "#6E685F", dark: "#9F988D" });
  });

  it("stops at a var() reference to a property that is not a colour token", () => {
    expect(() => readColourTokens(":root { --surface-paper: var(--color-missing); }")).toThrow(/--color-missing/);
  });

  it("stops at a colour token in a form it cannot read", () => {
    expect(() => readColourTokens(":root { --color-ink: #1F1C18; }")).toThrow(/--color-ink/);
  });
});

describe("findContrastFailures", () => {
  const tokens = readColourTokens(`
    :root {
      --color-paper: light-dark(#FFFFFF, #000000);
      --color-ink: light-dark(#000000, #FFFFFF);
      --color-faint: light-dark(#777777, #FFFFFF);
    }
  `);

  it("returns nothing when each pair reaches its ratio in both themes", () => {
    expect(findContrastFailures(tokens, [{ foreground: "--color-ink", background: "--color-paper", minimum: 4.5 }])).toEqual([]);
  });

  it("names the pair, the theme and the ratio when a pair falls below its minimum", () => {
    const failures = findContrastFailures(tokens, [{ foreground: "--color-faint", background: "--color-paper", minimum: 4.5 }]);

    expect(failures).toEqual(["--color-faint on --color-paper in the light theme is 4.47:1, below 4.5:1"]);
  });

  it("reports a pair that names a token that is not defined", () => {
    expect(findContrastFailures(tokens, [{ foreground: "--color-gone", background: "--color-paper", minimum: 3 }])).toEqual([
      "--color-gone is not a colour token",
    ]);
  });
});
