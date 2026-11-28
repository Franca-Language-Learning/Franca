// @vitest-environment node
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { checkBuild, packageNamesInSources, packageNamesInNotices } from "./check-third-party-licenses";

describe("packageNamesInSources", () => {
  it("reads package names from the source paths of a source map", () => {
    const names = packageNamesInSources([
      "../../src/main.tsx",
      "../../../node_modules/.pnpm/react@19.3.1/node_modules/react/cjs/react.production.js",
      "../../../node_modules/.pnpm/@tanstack+store@0.11.2/node_modules/@tanstack/store/dist/esm/index.js",
      "../../../node_modules/.pnpm/react@19.3.1/node_modules/react/index.js",
      "\u0000commonjsHelpers.js",
    ]);

    expect([...names].sort()).toEqual(["@tanstack/store", "react"]);
  });
});

describe("packageNamesInNotices", () => {
  it("reads the package lines of the notice file", () => {
    const names = packageNamesInNotices("Intro\n\nPackage: react\nVersion: 19.3.1\n\nPackage: @tanstack/store\n");

    expect([...names].sort()).toEqual(["@tanstack/store", "react"]);
  });
});

describe("checkBuild", () => {
  let dist: string;

  beforeEach(() => {
    dist = mkdtempSync(join(tmpdir(), "franca-dist-"));
    mkdirSync(join(dist, "assets"));
    const map = { version: 3, sources: ["../../node_modules/.pnpm/react@19.3.1/node_modules/react/index.js"] };
    writeFileSync(join(dist, "assets", "index.js.map"), JSON.stringify(map));
  });

  afterEach(() => {
    rmSync(dist, { recursive: true, force: true });
  });

  it("passes when the notice file lists the packages in the source maps", () => {
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), "Package: react\nVersion: 19.3.1\n");

    expect(checkBuild(dist)).toEqual([]);
  });

  it("reports a build without a notice file", () => {
    expect(checkBuild(dist)).toEqual([`${join(dist, "THIRD-PARTY-LICENSES.txt")} is missing.`]);
  });

  it("reports a bundled package that is missing from the notice file", () => {
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), "Package: react-dom\nVersion: 19.3.1\n");

    expect(checkBuild(dist)).toEqual(["react is in the bundle but not in THIRD-PARTY-LICENSES.txt."]);
  });

  it("reports a build without source maps, because the check needs them", () => {
    rmSync(join(dist, "assets", "index.js.map"));
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), "Package: react\n");

    expect(checkBuild(dist)).toEqual([`There are no source maps in ${dist}, so the bundled packages are not known.`]);
  });
});
