// @vitest-environment node
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { checkBuild, noticeSections, packagesInSources } from "./check-third-party-licenses.ts";

const RULE = `\n${"=".repeat(80)}\n\n`;

/** A notice file in the format of third-party-licenses.ts, with an introduction and one section per package. */
function notices(...sections: string[]): string {
  return ["Third-party software in the Franca web client\n", ...sections].join(RULE);
}

function section(name: string, version: string, licenceText = "MIT License\n\nCopyright (c) Meta Platforms, Inc.\n"): string {
  return `Package: ${name}\nVersion: ${version}\nLicence: MIT\n\n--- LICENSE ---\n${licenceText}`;
}

describe("packagesInSources", () => {
  it("reads package names and versions from the source paths of a source map", () => {
    const packages = packagesInSources([
      "../../src/main.tsx",
      "../../../node_modules/.pnpm/react@19.3.1/node_modules/react/cjs/react.production.js",
      "../../../node_modules/.pnpm/@tanstack+store@0.11.2/node_modules/@tanstack/store/dist/esm/index.js",
      "../../../node_modules/.pnpm/react@19.3.1/node_modules/react/index.js",
      "../../../node_modules/.pnpm/react-dom@19.3.1_react@19.3.1/node_modules/react-dom/index.js",
      "../../../node_modules/.pnpm/use-sync@1.6.0(react@19.3.1)/node_modules/use-sync/index.js",
      "\u0000commonjsHelpers.js",
    ]);

    expect([...packages].sort()).toEqual([
      "@tanstack/store@0.11.2",
      "react-dom@19.3.1",
      "react@19.3.1",
      "use-sync@1.6.0",
    ]);
  });

  it("gives the name alone for a package outside pnpm's store, whose version is not in the path", () => {
    expect([...packagesInSources(["../node_modules/react/index.js"])]).toEqual(["react"]);
  });
});

describe("noticeSections", () => {
  it("reads the name, version and licence text of each package section", () => {
    const sections = noticeSections(notices(section("react", "19.3.1"), section("@tanstack/store", "0.11.2", "")));

    expect(sections).toEqual([
      { name: "react", version: "19.3.1", hasLicenceText: true },
      { name: "@tanstack/store", version: "0.11.2", hasLicenceText: false },
    ]);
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

  it("passes when the notice file has the packages in the source maps with their licence texts", () => {
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), notices(section("react", "19.3.1")));

    expect(checkBuild(dist)).toEqual([]);
  });

  it("reports a build without a notice file", () => {
    expect(checkBuild(dist)).toEqual([`${join(dist, "THIRD-PARTY-LICENSES.txt")} is missing.`]);
  });

  it("reports a bundled package that is missing from the notice file", () => {
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), notices(section("react-dom", "19.3.1")));

    expect(checkBuild(dist)).toEqual(["react@19.3.1 is in the bundle but not in THIRD-PARTY-LICENSES.txt."]);
  });

  it("reports a bundled package that is in the notice file with another version", () => {
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), notices(section("react", "19.2.0")));

    expect(checkBuild(dist)).toEqual(["react@19.3.1 is in the bundle but not in THIRD-PARTY-LICENSES.txt."]);
  });

  it("reports a package whose section has no licence text", () => {
    const withoutText = "Package: react\nVersion: 19.3.1\nLicence: MIT\n\n--- LICENSE ---\n\n";
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), notices(withoutText));

    expect(checkBuild(dist)).toEqual(["react@19.3.1 has no licence text in THIRD-PARTY-LICENSES.txt."]);
  });

  it("reports a package whose section has no licence file at all", () => {
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), notices("Package: react\nVersion: 19.3.1\nLicence: MIT\n"));

    expect(checkBuild(dist)).toEqual(["react@19.3.1 has no licence text in THIRD-PARTY-LICENSES.txt."]);
  });

  it("reports a build without source maps, because the check needs them", () => {
    rmSync(join(dist, "assets", "index.js.map"));
    writeFileSync(join(dist, "THIRD-PARTY-LICENSES.txt"), notices(section("react", "19.3.1")));

    expect(checkBuild(dist)).toEqual([`There are no source maps in ${dist}, so the bundled packages are not known.`]);
  });
});
