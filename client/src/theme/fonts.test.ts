// @vitest-environment node
// The self-hosted fonts in fonts.css: which faces are bundled, where the files come from, and their licences.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";

const require = createRequire(import.meta.url);
// Read from disk, because Vitest turns CSS imports into empty modules.
const fontsCss = readFileSync(new URL("./fonts.css", import.meta.url), "utf8");
const tokensCss = readFileSync(new URL("./tokens.css", import.meta.url), "utf8");

/** The families, their npm packages, the subsets that are bundled, and whether an italic 400 face is bundled. */
const EXPECTED = {
  Jost: { package: "@fontsource/jost", subsets: ["latin", "latin-ext"], italic: true },
  Literata: { package: "@fontsource/literata", subsets: ["latin", "latin-ext"], italic: true },
  "Noto Sans Arabic": { package: "@fontsource/noto-sans-arabic", subsets: ["arabic"], italic: false },
} as const;
type Family = keyof typeof EXPECTED;

const WEIGHTS = ["400", "500", "600"];

/** The subset, weight and style in the name of a font file, such as jost-latin-ext-400-italic.woff2. */
const FILE_NAME = /-(latin-ext|latin|arabic)-(\d{3})-(normal|italic)\.woff2/;

interface FontFace {
  family: string;
  weight: string;
  style: string;
  display: string;
  unicodeRange: string;
  src: string;
}

function descriptor(block: string, name: string): string {
  const match = new RegExp(`(?:^|[;{\\s])${name}\\s*:\\s*([^;]+);`).exec(block);
  return match ? match[1]!.trim() : "";
}

function fontFaces(css: string): FontFace[] {
  return [...css.matchAll(/@font-face\s*\{([^}]*)\}/g)].map(([, block]) => ({
    family: descriptor(block!, "font-family").replace(/^["']|["']$/g, ""),
    weight: descriptor(block!, "font-weight"),
    style: descriptor(block!, "font-style"),
    display: descriptor(block!, "font-display"),
    unicodeRange: descriptor(block!, "unicode-range"),
    src: descriptor(block!, "src"),
  }));
}

function packageFolder(name: string): string {
  return dirname(require.resolve(`${name}/package.json`));
}

const faces = fontFaces(fontsCss);

describe("the bundled font faces", () => {
  it("are the three families upright in the weights 400, 500 and 600, and Jost and Literata in italic 400, in the listed subsets", () => {
    const expected = Object.entries(EXPECTED).flatMap(([family, { subsets, italic }]) =>
      subsets.flatMap((subset) => [
        ...WEIGHTS.map((weight) => `${family} ${subset} ${weight} normal`),
        ...(italic ? [`${family} ${subset} 400 italic`] : []),
      ]),
    );
    const found = faces.map((face) => {
      const [, subset, weight, style] = FILE_NAME.exec(face.src) ?? [];
      expect(`${weight} ${style}`, face.src).toBe(`${face.weight} ${face.style}`);
      return `${face.family} ${subset} ${face.weight} ${face.style}`;
    });
    expect(found.sort()).toEqual(expected.sort());
  });

  it("are loaded from the font packages in the build, with no address on another server", () => {
    for (const face of faces) {
      expect(face.src).toMatch(/^url\("@fontsource\/[\w-]+\/files\/[\w-]+\.woff2"\) format\("woff2"\)$/);
      expect(face.src).not.toMatch(/https?:|\/\//);
    }
  });

  it("point at files that are in the installed packages, in the package of their family", () => {
    for (const face of faces) {
      const path = /url\("([^"]+)"\)/.exec(face.src)![1]!;
      expect(path.startsWith(`${EXPECTED[face.family as Family].package}/`), path).toBe(true);
      expect(() => require.resolve(path), path).not.toThrow();
    }
  });

  it("have the unicode-range of their subset from the package, so a subset is downloaded only when a page needs it", () => {
    for (const face of faces) {
      const { package: name } = EXPECTED[face.family as Family];
      const ranges = JSON.parse(readFileSync(join(packageFolder(name), "unicode.json"), "utf8")) as Record<string, string>;
      const subset = FILE_NAME.exec(face.src)![1]!;
      expect(face.unicodeRange, `${face.family} ${subset} ${face.weight}`).toBe(ranges[subset]);
    }
  });

  it("show the text in a fallback font until the font has loaded", () => {
    for (const face of faces) {
      expect(face.display).toBe("swap");
    }
  });
});

describe("the font packages", () => {
  for (const [family, { package: name }] of Object.entries(EXPECTED)) {
    it(`${name} is under the SIL Open Font License 1.1 and has its licence text`, () => {
      const folder = packageFolder(name);
      const manifest = JSON.parse(readFileSync(join(folder, "package.json"), "utf8")) as { license: string };
      expect(manifest.license).toBe("OFL-1.1");
      const licence = readFileSync(join(folder, "LICENSE"), "utf8");
      expect(licence).toContain("SIL Open Font License, Version 1.1");
      expect(licence).toContain(family === "Noto Sans Arabic" ? "Noto" : family);
    });
  }

  it("are pinned to an exact version in package.json", () => {
    const manifest = JSON.parse(readFileSync(new URL("../../package.json", import.meta.url), "utf8")) as {
      dependencies: Record<string, string>;
    };
    for (const { package: name } of Object.values(EXPECTED)) {
      expect(manifest.dependencies[name], name).toMatch(/^\d+\.\d+\.\d+$/);
    }
  });
});

describe("the font stacks", () => {
  it("put Jost before Noto for the interface and Literata before Noto for the course language", () => {
    expect(tokensCss).toMatch(/--font-interface:\s*"Jost", "Noto Sans Arabic",/);
    expect(tokensCss).toMatch(/--font-course:\s*"Literata", "Noto Sans Arabic",/);
  });
});
