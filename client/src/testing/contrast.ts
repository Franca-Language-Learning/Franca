/**
 * Contrast checks for the colour tokens (story E13-002), used by src/theme/tokens.test.ts.
 *
 * The ratio is the one in WCAG 2.2 (relative luminance of sRGB colours). Colour tokens in tokens.css are written as
 * light-dark(<light>, <dark>) with six-digit hex, or as var(--another-token), and both forms are read here.
 */

/** The value of a colour token in the light and the dark theme, as #RRGGBB. */
export interface ThemedColour {
  light: string;
  dark: string;
}

/** A foreground and a background token, and the lowest contrast ratio allowed between them. */
export interface ContrastPair {
  foreground: string;
  background: string;
  minimum: number;
}

const HEX_COLOUR = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i;
const THEMES = ["light", "dark"] as const;

function relativeLuminance(colour: string): number {
  const match = HEX_COLOUR.exec(colour);
  if (match === null) {
    throw new Error(`${colour} is not a colour in the form #RRGGBB`);
  }
  const [red, green, blue] = match.slice(1).map((hex) => {
    const channel = parseInt(hex, 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

/** The WCAG contrast ratio of two #RRGGBB colours, from 1 to 21. The order of the colours does not matter. */
export function contrastRatio(first: string, second: string): number {
  const [lighter, darker] = [relativeLuminance(first), relativeLuminance(second)].sort((a, b) => b - a) as [number, number];
  return (lighter + 0.05) / (darker + 0.05);
}

/**
 * Returns the colour tokens of a style sheet: the custom properties named --color-*, --surface-* and --focus-ring-color,
 * with var() references followed. Properties whose names end in -edge are borders, not colours, and are left out.
 * The first declaration of a token is read. Later ones, such as those for prefers-contrast: more, are left out.
 */
export function readColourTokens(css: string): Map<string, ThemedColour> {
  const declared = new Map<string, string>();
  for (const [, name, value] of css.matchAll(/(--(?:color-|surface-|focus-ring-color)[\w-]*)\s*:\s*([^;]+);/g)) {
    if (!name!.endsWith("-edge") && !declared.has(name!)) {
      declared.set(name!, value!.trim());
    }
  }

  const resolve = (name: string, seen: readonly string[]): ThemedColour => {
    const value = declared.get(name);
    if (value === undefined) {
      throw new Error(`${seen.at(-1)} refers to ${name}, which is not a colour token`);
    }
    const pair = /^light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)$/i.exec(value);
    if (pair !== null) {
      return { light: pair[1]!, dark: pair[2]! };
    }
    const reference = /^var\((--[\w-]+)\)$/.exec(value);
    if (reference !== null && !seen.includes(reference[1]!)) {
      return resolve(reference[1]!, [...seen, name]);
    }
    throw new Error(`${name} is "${value}", which is not light-dark(#RRGGBB, #RRGGBB) or var() of another colour token`);
  };

  return new Map([...declared.keys()].map((name) => [name, resolve(name, [])]));
}

/** Returns a line for each pair that is below its minimum in a theme, or an empty list. */
export function findContrastFailures(tokens: ReadonlyMap<string, ThemedColour>, pairs: readonly ContrastPair[]): string[] {
  const failures: string[] = [];
  for (const { foreground, background, minimum } of pairs) {
    const missing = [foreground, background].filter((name) => !tokens.has(name));
    if (missing.length > 0) {
      failures.push(...missing.map((name) => `${name} is not a colour token`));
      continue;
    }
    for (const theme of THEMES) {
      const ratio = contrastRatio(tokens.get(foreground)![theme], tokens.get(background)![theme]);
      if (ratio < minimum) {
        // Rounded down, so that a ratio just below the minimum is not written as the minimum.
        const shown = (Math.floor(ratio * 100) / 100).toFixed(2);
        failures.push(`${foreground} on ${background} in the ${theme} theme is ${shown}:1, below ${minimum}:1`);
      }
    }
  }
  return failures;
}
