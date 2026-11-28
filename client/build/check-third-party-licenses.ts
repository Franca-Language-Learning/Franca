/**
 * Checks the built client's THIRD-PARTY-LICENSES.txt against the source maps of the build.
 *
 *   node build/check-third-party-licenses.ts [dist]
 *
 * The source maps list the files that went into the bundle, so the npm packages read from them are independent of
 * the plugin that wrote the notice file (third-party-licenses.ts). The check fails when the notice file is missing,
 * when a package in the source maps is not in it with the same version, or when a package's section has no licence
 * text. It runs at the end of `pnpm build`, so the client build in the caddy image is checked too.
 *
 * This file imports nothing but Node's own modules, so Node 22.18 or later runs it as it is, without a build step.
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { argv, exit } from "node:process";
import { pathToFileURL } from "node:url";

const NOTICE_FILE_NAME = "THIRD-PARTY-LICENSES.txt";
const NODE_MODULES = "node_modules/";
const PNPM_STORE = "node_modules/.pnpm/";
/** The line between the sections of the notice file, as third-party-licenses.ts writes it. */
const SECTION_RULE = `\n${"=".repeat(80)}\n\n`;

/** A package section of the notice file. */
export interface NoticeSection {
  name: string;
  version: string;
  /** Whether the section has a "--- <file> ---" line followed by text. */
  hasLicenceText: boolean;
}

/**
 * Returns the version of a package from the folder name in pnpm's store, such as react-dom@19.3.1_react@19.3.1 or
 * @tanstack+store@0.11.2, or undefined when the path is not in the store or the folder is another package's.
 */
function versionInPnpmStore(path: string, name: string): string | undefined {
  const start = path.lastIndexOf(PNPM_STORE);
  if (start === -1) {
    return undefined;
  }
  const folder = path.slice(start + PNPM_STORE.length).split("/")[0] ?? "";
  const separator = folder.indexOf("@", 1);
  if (separator === -1 || folder.slice(0, separator) !== name.replace("/", "+")) {
    return undefined;
  }
  return folder.slice(separator + 1).split(/[_(]/)[0] || undefined;
}

/**
 * Returns the npm packages that the given source paths are in, as name@version. The version is read from the folder
 * in pnpm's store. A package outside the store is given by its name alone.
 */
export function packagesInSources(sources: readonly string[]): Set<string> {
  const packages = new Set<string>();
  for (const source of sources) {
    const path = source.replaceAll("\\", "/");
    const start = path.lastIndexOf(NODE_MODULES);
    if (start === -1) {
      continue;
    }
    const segments = path.slice(start + NODE_MODULES.length).split("/");
    const name = segments[0]?.startsWith("@") ? segments.slice(0, 2).join("/") : segments[0];
    if (name) {
      const version = versionInPnpmStore(path, name);
      packages.add(version === undefined ? name : `${name}@${version}`);
    }
  }
  return packages;
}

/** Returns the package sections of a notice file, with whether each has licence text. */
export function noticeSections(text: string): NoticeSection[] {
  const sections: NoticeSection[] = [];
  for (const part of text.split(SECTION_RULE)) {
    const heading = /^Package: (\S+)\nVersion: (\S+)\n/.exec(part);
    if (heading === null) {
      continue;
    }
    const files = part.split(/^--- .+ ---$/m).slice(1);
    sections.push({
      name: heading[1]!,
      version: heading[2]!,
      hasLicenceText: files.length > 0 && files.every((file) => file.trim() !== ""),
    });
  }
  return sections;
}

function sourceMapsIn(directory: string): string[] {
  return readdirSync(directory, { recursive: true, encoding: "utf8" })
    .filter((path) => path.endsWith(".map"))
    .map((path) => join(directory, path));
}

/** Checks a build folder and returns the problems found, or an empty list. */
export function checkBuild(dist: string): string[] {
  const noticePath = join(dist, NOTICE_FILE_NAME);
  if (!existsSync(noticePath)) {
    return [`${noticePath} is missing.`];
  }
  const maps = sourceMapsIn(dist);
  if (maps.length === 0) {
    return [`There are no source maps in ${dist}, so the bundled packages are not known.`];
  }
  const bundled = new Set<string>();
  for (const map of maps) {
    const { sources } = JSON.parse(readFileSync(map, "utf8")) as { sources: string[] };
    for (const found of packagesInSources(sources)) {
      bundled.add(found);
    }
  }
  const sections = noticeSections(readFileSync(noticePath, "utf8"));
  const listed = new Set(sections.flatMap((section) => [section.name, `${section.name}@${section.version}`]));
  const missing = [...bundled]
    .filter((found) => !listed.has(found))
    .sort()
    .map((found) => `${found} is in the bundle but not in ${NOTICE_FILE_NAME}.`);
  const withoutText = sections
    .filter((section) => !section.hasLicenceText)
    .map((section) => `${section.name}@${section.version} has no licence text in ${NOTICE_FILE_NAME}.`);
  return [...missing, ...withoutText];
}

if (argv[1] !== undefined && import.meta.url === pathToFileURL(argv[1]).href) {
  const dist = argv[2] ?? "dist";
  const problems = checkBuild(dist);
  for (const problem of problems) {
    console.error(problem);
  }
  if (problems.length > 0) {
    exit(1);
  }
  console.log(`${NOTICE_FILE_NAME} lists the packages in the source maps of ${dist} with their licence texts.`);
}
