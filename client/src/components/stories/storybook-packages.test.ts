// The Storybook packages of the component library (story E13-004) and the glob override that is there for one of them.
// pnpm-workspace.yaml overrides glob under Storybook's docgen plugin, because the plugin asks for glob 13, which has
// advisories. The second test fails when the installed plugin no longer asks for glob 13, or is no longer installed, so
// that the override is removed in the pull request that updates Storybook (docs/package-updates.md).
import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const REPOSITORY = `${import.meta.dirname}/../../../..`;
const DOCGEN_PLUGIN = "@joshwooding/vite-plugin-react-docgen-typescript";

function readJson(path: string): { dependencies?: Record<string, string>; devDependencies?: Record<string, string> } {
  return JSON.parse(readFileSync(path, "utf-8"));
}

describe("the Storybook packages", () => {
  it("are pinned to one exact version, so that they are updated together", () => {
    const { devDependencies = {} } = readJson(`${REPOSITORY}/client/package.json`);
    const versions = Object.entries(devDependencies).filter(([name]) => name === "storybook" || name.startsWith("@storybook/"));
    expect(versions.length).toBeGreaterThanOrEqual(3);
    for (const [name, version] of versions) expect(version, name).toMatch(/^\d+\.\d+\.\d+$/);
    expect(new Set(versions.map(([, version]) => version)).size).toBe(1);
  });

  it("need the glob override while Storybook's docgen plugin asks for glob 13", () => {
    expect(readFileSync(`${REPOSITORY}/pnpm-workspace.yaml`, "utf-8")).toContain(`"${DOCGEN_PLUGIN}>glob": 14.0.6`);
    const store = `${REPOSITORY}/node_modules/.pnpm`;
    const installed = readdirSync(store).filter((folder) => folder.startsWith(`${DOCGEN_PLUGIN.replace("/", "+")}@`));
    expect(installed, `${DOCGEN_PLUGIN} is no longer installed: remove its glob override from pnpm-workspace.yaml`).not.toHaveLength(0);
    for (const folder of installed) {
      const { dependencies = {} } = readJson(`${store}/${folder}/node_modules/${DOCGEN_PLUGIN}/package.json`);
      expect(dependencies.glob, `${folder} no longer asks for glob 13: remove its glob override from pnpm-workspace.yaml`).toMatch(/^\^13\./);
    }
  });
});
