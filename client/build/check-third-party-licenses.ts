/**
 * Checks the built client's THIRD-PARTY-LICENSES.txt against the source maps of the build.
 *
 *   node build/check-third-party-licenses.ts [dist]
 *
 * The source maps list the files that went into the bundle, so the npm packages read from them are independent of
 * the plugin that wrote the notice file (third-party-licenses.ts). The check fails when the notice file is missing or
 * when a package in the source maps is not in it. It runs at the end of `pnpm build`, so the client build in the
 * caddy image is checked too.
 *
 * This file imports nothing but Node's own modules, so Node runs it as it is, without a build step.
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { argv, exit } from "node:process";
import { pathToFileURL } from "node:url";

const NOTICE_FILE_NAME = "THIRD-PARTY-LICENSES.txt";
const NODE_MODULES = "node_modules/";

/** Returns the names of the npm packages that the given source paths are in. */
export function packageNamesInSources(sources: readonly string[]): Set<string> {
  const names = new Set<string>();
  for (const source of sources) {
    const path = source.replaceAll("\\", "/");
    const start = path.lastIndexOf(NODE_MODULES);
    if (start === -1) {
      continue;
    }
    const segments = path.slice(start + NODE_MODULES.length).split("/");
    const name = segments[0]?.startsWith("@") ? segments.slice(0, 2).join("/") : segments[0];
    if (name) {
      names.add(name);
    }
  }
  return names;
}

/** Returns the package names in the "Package:" lines of a notice file. */
export function packageNamesInNotices(text: string): Set<string> {
  return new Set([...text.matchAll(/^Package: (\S+)$/gm)].map((match) => match[1]!));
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
    for (const name of packageNamesInSources(sources)) {
      bundled.add(name);
    }
  }
  const listed = packageNamesInNotices(readFileSync(noticePath, "utf8"));
  return [...bundled]
    .filter((name) => !listed.has(name))
    .sort()
    .map((name) => `${name} is in the bundle but not in ${NOTICE_FILE_NAME}.`);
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
  console.log(`${NOTICE_FILE_NAME} lists the packages in the source maps of ${dist}.`);
}
