/**
 * The third-party licence notices of the built client.
 *
 * Most packages in the production bundle are under MIT or Apache-2.0. Under those licences, the copyright and licence
 * notice have to go with copies of the code, and the fonts are under the SIL Open Font License, which asks the same.
 * This Vite plugin reads the modules that went into the bundle and the files that assets were copied from, finds the
 * npm package that each is in, and writes THIRD-PARTY-LICENSES.txt at the root of the build output, with the name,
 * version, licence and licence files of the packages. Caddy serves the file at /THIRD-PARTY-LICENSES.txt.
 *
 * The build stops if a bundled package has no licence file, because the notice for that package would be missing.
 * check-third-party-licenses.ts checks the result against the source maps after the build.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { cwd } from "node:process";
import type { Plugin } from "vite";

export const NOTICE_FILE_NAME = "THIRD-PARTY-LICENSES.txt";

/** A licence, copying or notice file of a package, with its text. */
export interface LicenseFile {
  fileName: string;
  text: string;
}

/** A package whose code is in the bundle. */
export interface BundledPackage {
  name: string;
  version: string;
  /** The licence named in the package's package.json, usually an SPDX expression. */
  license: string;
  licenseFiles: LicenseFile[];
}

const NODE_MODULES = "/node_modules/";
const LICENSE_FILE_PATTERN = /^(licen[cs]e|copying|notice)([.-].*)?$/i;

/**
 * Returns the folder of the npm package that a module ID belongs to, with forward slashes, or undefined for a module
 * that is not in node_modules (Franca's own code and the virtual modules of plugins).
 */
export function packageDirectoryOf(moduleId: string): string | undefined {
  if (moduleId.startsWith("\0")) {
    return undefined;
  }
  const path = moduleId.split("?")[0]!.replaceAll("\\", "/");
  const start = path.lastIndexOf(NODE_MODULES);
  if (start === -1) {
    return undefined;
  }
  const segments = path.slice(start + NODE_MODULES.length).split("/");
  const nameLength = segments[0]?.startsWith("@") ? 2 : 1;
  if (segments.length <= nameLength) {
    return undefined;
  }
  return path.slice(0, start + NODE_MODULES.length) + segments.slice(0, nameLength).join("/");
}

function readLicenseFiles(directory: string): LicenseFile[] {
  return readdirSync(directory, { withFileTypes: true })
    .filter((entry) => entry.isFile() && LICENSE_FILE_PATTERN.test(entry.name))
    .map((entry) => entry.name)
    .sort()
    .map((fileName) => ({ fileName, text: readFileSync(join(directory, fileName), "utf8") }));
}

function readPackage(directory: string): BundledPackage {
  const manifest = JSON.parse(readFileSync(join(directory, "package.json"), "utf8")) as {
    name: string;
    version: string;
    license?: string;
  };
  const licenseFiles = readLicenseFiles(directory);
  if (licenseFiles.length === 0) {
    throw new Error(
      `${manifest.name}@${manifest.version} has no licence file in ${directory}, ` +
        `so its notice cannot be put in ${NOTICE_FILE_NAME}. Check the package's licence before it is used.`,
    );
  }
  return { name: manifest.name, version: manifest.version, license: manifest.license ?? "not given", licenseFiles };
}

/** Returns the packages that the given modules come from, one entry per name and version, sorted by name. */
export function collectPackages(moduleIds: Iterable<string>): BundledPackage[] {
  const directories = new Set<string>();
  for (const id of moduleIds) {
    const directory = packageDirectoryOf(id);
    if (directory !== undefined) {
      directories.add(directory);
    }
  }
  const packages = new Map<string, BundledPackage>();
  for (const directory of directories) {
    const found = readPackage(directory);
    packages.set(`${found.name}@${found.version}`, found);
  }
  return [...packages.values()].sort(
    (a, b) => a.name.localeCompare(b.name, "en") || a.version.localeCompare(b.version, "en"),
  );
}

const INTRODUCTION = `Third-party software in the Franca web client

The Franca web client is licensed under the Apache License 2.0. Its source code is
at https://github.com/Franca-Language-Learning/Franca.

The built client contains code from the packages listed below. The packages are
under their own licences. The licence files below were copied from the packages as
they were installed for this build.
`;

/** Returns the text of THIRD-PARTY-LICENSES.txt for the given packages. */
export function renderNotices(packages: readonly BundledPackage[]): string {
  const sections = packages.map((found) => {
    const files = found.licenseFiles.map((file) => `--- ${file.fileName} ---\n${file.text.trimEnd()}\n`);
    return `Package: ${found.name}\nVersion: ${found.version}\nLicence: ${found.license}\n\n${files.join("\n")}`;
  });
  const rule = `\n${"=".repeat(80)}\n\n`;
  return [INTRODUCTION, ...sections].join(rule);
}

/** The parts of the build output that are read here: the modules of a chunk, and the original files of an asset. */
type BundleOutput =
  | { type: "chunk"; modules: Record<string, unknown> }
  | { type: "asset"; originalFileNames: readonly string[] };

/**
 * Returns the source paths of the build output: the modules in the chunks, and the files that assets were copied
 * from, such as the font files that the style sheets take from the @fontsource packages. Vite gives the files of
 * assets relative to its root, so they are resolved against viteRoot, and the result does not depend on the folder
 * that the build is run from.
 */
export function bundledSourcePaths(bundle: Record<string, BundleOutput>, viteRoot: string): string[] {
  return Object.values(bundle).flatMap((output) =>
    output.type === "chunk"
      ? Object.keys(output.modules)
      : output.originalFileNames.map((fileName) => resolve(viteRoot, fileName).replaceAll("\\", "/")),
  );
}

/** The Vite plugin that writes THIRD-PARTY-LICENSES.txt into the build output. */
export function thirdPartyLicenses(): Plugin {
  let viteRoot = cwd();
  return {
    name: "franca-third-party-licenses",
    apply: "build",
    configResolved(config) {
      viteRoot = config.root;
    },
    generateBundle(_options, bundle) {
      const packages = collectPackages(bundledSourcePaths(bundle, viteRoot));
      this.emitFile({ type: "asset", fileName: NOTICE_FILE_NAME, source: renderNotices(packages) });
    },
  };
}
