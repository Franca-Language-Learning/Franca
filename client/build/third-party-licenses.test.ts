// @vitest-environment node
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  collectPackages,
  NOTICE_FILE_NAME,
  bundledSourcePaths,
  packageDirectoryOf,
  renderNotices,
} from "./third-party-licenses";

let root: string;

beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), "franca-licences-"));
});

afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

/** Writes a package with the given files into a pnpm-style folder and returns the package's folder. */
function writePackage(name: string, version: string, license: string, files: Record<string, string>): string {
  const directory = join(root, "node_modules", ".pnpm", `${name.replace("/", "+")}@${version}`, "node_modules", name);
  mkdirSync(directory, { recursive: true });
  writeFileSync(join(directory, "package.json"), JSON.stringify({ name, version, license }));
  for (const [fileName, text] of Object.entries(files)) {
    writeFileSync(join(directory, fileName), text);
  }
  mkdirSync(join(directory, "dist"), { recursive: true });
  writeFileSync(join(directory, "dist", "index.js"), "export {};");
  return directory;
}

describe("packageDirectoryOf", () => {
  it("returns the folder of a package in a pnpm store", () => {
    expect(packageDirectoryOf("/w/node_modules/.pnpm/react@19.3.1/node_modules/react/cjs/react.production.js")).toBe(
      "/w/node_modules/.pnpm/react@19.3.1/node_modules/react",
    );
  });

  it("keeps the scope of a scoped package", () => {
    expect(
      packageDirectoryOf("/w/node_modules/.pnpm/@tanstack+store@0.11.2/node_modules/@tanstack/store/dist/esm/index.js"),
    ).toBe("/w/node_modules/.pnpm/@tanstack+store@0.11.2/node_modules/@tanstack/store");
  });

  it("drops the query part that plugins add to module IDs", () => {
    expect(packageDirectoryOf("/w/node_modules/react/index.js?commonjs-es-import")).toBe("/w/node_modules/react");
  });

  it("returns undefined for Franca's own modules and for virtual modules", () => {
    expect(packageDirectoryOf("/w/client/src/main.tsx")).toBeUndefined();
    expect(packageDirectoryOf("\0vite/preload-helper.js")).toBeUndefined();
  });

  it("reads Windows paths", () => {
    expect(packageDirectoryOf("C:\\w\\node_modules\\clsx\\dist\\clsx.mjs")).toBe("C:/w/node_modules/clsx");
  });
});

describe("collectPackages", () => {
  it("reads the name, version, licence and licence files of the packages that modules come from", () => {
    const react = writePackage("react", "19.3.1", "MIT", { LICENSE: "MIT License\n\nCopyright (c) Meta Platforms" });
    const aria = writePackage("react-aria", "3.53.1", "Apache-2.0", {
      LICENSE: "Apache License text",
      NOTICE: "Copyright 2019 Adobe",
      "README.md": "not a licence",
    });

    const packages = collectPackages([
      join(react, "dist", "index.js"),
      join(react, "package.json"),
      join(aria, "dist", "index.js"),
      join(root, "client", "src", "main.tsx"),
    ]);

    expect(packages).toEqual([
      {
        name: "react",
        version: "19.3.1",
        license: "MIT",
        licenseFiles: [{ fileName: "LICENSE", text: "MIT License\n\nCopyright (c) Meta Platforms" }],
      },
      {
        name: "react-aria",
        version: "3.53.1",
        license: "Apache-2.0",
        licenseFiles: [
          { fileName: "LICENSE", text: "Apache License text" },
          { fileName: "NOTICE", text: "Copyright 2019 Adobe" },
        ],
      },
    ]);
  });

  it("finds licence files whatever their case and extension", () => {
    const clsx = writePackage("clsx", "2.1.1", "MIT", { license: "lower case", "LICENCE.md": "British spelling" });

    const [found] = collectPackages([join(clsx, "dist", "index.js")]);

    expect(found?.licenseFiles.map((file) => file.fileName)).toEqual(["LICENCE.md", "license"]);
  });

  it("sorts the packages by name", () => {
    const b = writePackage("b-package", "1.0.0", "MIT", { LICENSE: "b" });
    const a = writePackage("@scope/a-package", "2.0.0", "MIT", { LICENSE: "a" });

    const names = collectPackages([join(b, "dist", "index.js"), join(a, "dist", "index.js")]).map((p) => p.name);

    expect(names).toEqual(["@scope/a-package", "b-package"]);
  });

  it("stops with the package's name when a package has no licence file", () => {
    const bare = writePackage("bare-package", "1.0.0", "MIT", {});

    expect(() => collectPackages([join(bare, "dist", "index.js")])).toThrow(/bare-package@1\.0\.0 has no licence file/);
  });
});

describe("renderNotices", () => {
  it("lists each package with its version, licence and licence texts", () => {
    const text = renderNotices([
      {
        name: "react",
        version: "19.3.1",
        license: "MIT",
        licenseFiles: [{ fileName: "LICENSE", text: "MIT License\n\nCopyright (c) Meta Platforms\n" }],
      },
    ]);

    expect(text).toContain("Package: react\nVersion: 19.3.1\nLicence: MIT\n");
    expect(text).toContain("--- LICENSE ---\nMIT License\n\nCopyright (c) Meta Platforms\n");
    expect(text).toContain("https://github.com/Franca-Language-Learning/Franca");
  });

  it("has a stable file name, so the file can be linked", () => {
    expect(NOTICE_FILE_NAME).toBe("THIRD-PARTY-LICENSES.txt");
  });
});

describe("bundledSourcePaths", () => {
  it("lists the modules of the chunks and the original files of the assets, resolved against the Vite root", () => {
    // Vite gives the original file of an asset relative to its root, which is client/.
    const paths = bundledSourcePaths(
      {
        "index.js": { type: "chunk", modules: { "/w/node_modules/react/index.js": {}, "/w/client/src/main.tsx": {} } },
        "jost-latin-400.woff2": {
          type: "asset",
          originalFileNames: [
            "../node_modules/.pnpm/@fontsource+jost@5.3.0/node_modules/@fontsource/jost/files/jost-latin-400-normal.woff2",
          ],
        },
        "literata-latin-400.woff2": {
          type: "asset",
          originalFileNames: ["node_modules/@fontsource/literata/files/literata-latin-400-normal.woff2"],
        },
        "THIRD-PARTY-LICENSES.txt": { type: "asset", originalFileNames: [] },
      },
      "/w/client",
    );

    expect(paths).toEqual([
      "/w/node_modules/react/index.js",
      "/w/client/src/main.tsx",
      "/w/node_modules/.pnpm/@fontsource+jost@5.3.0/node_modules/@fontsource/jost/files/jost-latin-400-normal.woff2",
      "/w/client/node_modules/@fontsource/literata/files/literata-latin-400-normal.woff2",
    ]);
  });

  it("finds the font package from a relative asset path whatever the working directory", () => {
    const jost = writePackage("@fontsource/jost", "0.0.1-fixture", "OFL-1.1", { LICENSE: "SIL Open Font License, Version 1.1" });
    const client = join(root, "client");
    mkdirSync(client);
    const relative = join("..", jost.slice(root.length + 1), "dist", "index.js");

    const paths = bundledSourcePaths({ "font.woff2": { type: "asset", originalFileNames: [relative] } }, client);

    expect(collectPackages(paths).map((found) => found.name)).toEqual(["@fontsource/jost"]);
  });
});
