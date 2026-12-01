// Media files through signed links, with range requests (story E04-004). These tests are run in Firefox and WebKit as
// well as Chromium (playwright.config.ts), because the engines differ in how they fetch and seek video.
//
// There is no player screen yet, so the test puts a <video> element on the home page. The video is made by the server's
// test helper (server/tests/media_fixture.py). It is 60 seconds long, red in the first half and blue in the second, and
// padded so that the browser fetches later parts with range requests.
//
// The tests at the end are for SVG and PDF files from a pack (story E01-026). Caddy sends a sandbox policy with media
// files, and PDF files as downloads (infra/caddy/Caddyfile, (media_headers)). The preview server sends the same headers
// (build/security-headers.ts). The tests write the files themselves, because the content guard refuses media files in
// the repository.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { expect, test, watchPolicyViolations } from "./fixtures";
import { signInAsOwner } from "./helpers";

/** Stores the fixture video and the files, given by path and MIME type, in the test server's media store, puts them into
 * the active version of the fx pack, and returns their SHA-256 values, the video's first. The helper can be run more
 * than once. */
function storeFixtureFiles(files: [path: string, mime: string][]): string[] {
  return execFileSync(
    "uv",
    ["run", "python", "tests/media_fixture.py", ...files.flat()],
    {
      cwd: "../server",
      env: {
        ...process.env,
        PYTHONPATH: "src",
        FRANCA_DATABASE_PATH: "e2e.db",
        FRANCA_MEDIA_PATH: "e2e-media",
      },
      encoding: "utf-8",
    },
  )
    .trim()
    .split("\n");
}

interface MediaLink {
  url: string;
  mime: string;
  byteSize: number;
}

async function freshLink(page: Page, sha256: string): Promise<MediaLink> {
  const answer = await page.request.get(`/api/v1/media/${sha256}/link`);
  expect(answer.status()).toBe(200);
  return (await answer.json()) as MediaLink;
}

/** Seeks the video to the time and gives the colour of the frame shown there, read from a canvas. */
async function colourAt(
  page: Page,
  seconds: number,
): Promise<{ time: number; red: number; blue: number }> {
  return page.evaluate(async (target) => {
    const video = document.querySelector("video") as HTMLVideoElement;
    const seeked = new Promise((resolve) =>
      video.addEventListener("seeked", resolve, { once: true }),
    );
    video.currentTime = target;
    await seeked;
    while (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d") as CanvasRenderingContext2D;
    context.drawImage(video, 0, 0);
    const [red, , blue] = context.getImageData(
      canvas.width / 2,
      canvas.height / 2,
      1,
      1,
    ).data;
    return { time: video.currentTime, red: red ?? 0, blue: blue ?? 0 };
  }, seconds);
}

// An SVG file with a script, an event handler and a picture (story E01-026). If any of the code ran, the title would
// change and the browser would ask for the health route with svg-script in the address.
const SCRIPTED_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="64" height="48" onload="document.title = 'handler ran'; new Image().src = '/api/v1/health?svg-script=handler'">
  <title>fixture picture</title>
  <rect width="64" height="48" fill="rgb(0, 160, 0)"/>
  <script>document.title = "script ran"; new Image().src = "/api/v1/health?svg-script=script";</script>
</svg>
`;

// A PDF file with one empty page.
const PDF = `%PDF-1.4
1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj
2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj
3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 72 72]>> endobj
trailer <</Root 1 0 R>>
%%EOF
`;

let video = "";
let svg = "";
let pdf = "";

test.beforeAll(() => {
  const folder = mkdtempSync(join(tmpdir(), "franca-media-"));
  writeFileSync(join(folder, "scripted.svg"), SCRIPTED_SVG);
  writeFileSync(join(folder, "page.pdf"), PDF);
  [video = "", svg = "", pdf = ""] = storeFixtureFiles([
    [join(folder, "scripted.svg"), "image/svg+xml"],
    [join(folder, "page.pdf"), "application/pdf"],
  ]);
});

test.beforeEach(async ({ context, page }) => {
  await signInAsOwner(context);
  await page.goto("/");
});

test("a video seeks through its signed link with range requests", async ({
  page,
}) => {
  const link = await freshLink(page, video);
  expect(link.mime).toBe("video/webm");
  const fileAnswers: { status: number; range: string | null }[] = [];
  page.on("response", (response) => {
    if (response.url().includes(`/api/v1/media/${video}?`)) {
      fileAnswers.push({
        status: response.status(),
        range: response.headers()["content-range"] ?? null,
      });
    }
  });

  const duration = await page.evaluate(async (url) => {
    const element = document.createElement("video");
    element.muted = true;
    element.preload = "metadata";
    const loaded = new Promise<void>((resolve, reject) => {
      element.addEventListener("loadedmetadata", () => resolve(), {
        once: true,
      });
      element.addEventListener(
        "error",
        () => reject(new Error(`media error ${element.error?.code}`)),
        { once: true },
      );
    });
    element.src = url;
    document.body.append(element);
    await loaded;
    return element.duration;
  }, link.url);
  expect(duration).toBeCloseTo(60, 0);

  const late = await colourAt(page, 45);
  expect(late.time).toBeCloseTo(45, 0);
  expect(late.blue).toBeGreaterThan(150);
  expect(late.red).toBeLessThan(100);

  const early = await colourAt(page, 10);
  expect(early.time).toBeCloseTo(10, 0);
  expect(early.red).toBeGreaterThan(150);
  expect(early.blue).toBeLessThan(100);

  // No request was refused. WebKit asks for the file without a range once, and gets the whole file, and Playwright lists
  // one WebKit request with status 0, which is a request that WebKit cancelled. A file this large is not read to its end
  // before the seek, so the browser asks for a part that starts later.
  const seen = JSON.stringify(fileAnswers);
  expect(
    fileAnswers.every((answer) => [0, 200, 206].includes(answer.status)),
    seen,
  ).toBe(true);
  const starts = fileAnswers.map((answer) =>
    Number(/^bytes (\d+)-/.exec(answer.range ?? "")?.[1] ?? -1),
  );
  expect(Math.max(...starts), seen).toBeGreaterThan(0);
});

test("the file route answers ranges and refuses a range outside the file", async ({
  page,
}) => {
  const link = await freshLink(page, video);
  const part = await page.request.get(link.url, {
    headers: { Range: "bytes=100-199" },
  });
  expect(part.status()).toBe(206);
  expect(part.headers()["content-range"]).toBe(
    `bytes 100-199/${link.byteSize}`,
  );
  expect((await part.body()).length).toBe(100);
  expect(part.headers()["cache-control"]).toMatch(/^private, max-age=\d+$/);

  const outside = await page.request.get(link.url, {
    headers: { Range: `bytes=${link.byteSize}-` },
  });
  expect(outside.status()).toBe(416);
  expect(outside.headers()["content-range"]).toBe(`bytes */${link.byteSize}`);

  const changed = await page.request.get(
    link.url.replace("signature=", "signature=x"),
  );
  expect(changed.status()).toBe(403);
  expect(changed.headers()["cache-control"]).toBe("no-store");
});

test("an SVG file with a script runs no code when it is opened on its own", async ({
  browser,
  page,
}) => {
  const link = await freshLink(page, svg);
  const answer = await page.request.get(link.url);
  expect(answer.headers()["content-security-policy"]).toMatch(
    /^sandbox; default-src 'none';/,
  );
  expect(answer.headers()["x-content-type-options"]).toBe("nosniff");

  // The SVG file's code is refused on purpose, and the browsers report that in different ways, so the file is opened in
  // a context of its own, where a refused script is allowed and any other violation fails the test.
  const context = await browser.newContext();
  const violations: string[] = [];
  await watchPolicyViolations(context, violations);
  await signInAsOwner(context);
  const svgPage = await context.newPage();
  const scriptRequests: string[] = [];
  svgPage.on("request", (request) => {
    if (request.url().includes("svg-script")) {
      scriptRequests.push(request.url());
    }
  });
  const opened = await svgPage.goto(link.url);
  expect(opened?.status()).toBe(200);

  // In a sandbox without allow-same-origin, the document has an opaque origin, which is written "null". Playwright
  // reads the title and the origin through the browser's debugging protocol, which works while page scripts are off.
  const seen = await svgPage.evaluate(() => ({
    title: document.title,
    origin: window.origin,
  }));
  expect(seen).toEqual({ title: "fixture picture", origin: "null" });
  // The SVG file's code would have run before the load event, which goto waits for.
  expect(scriptRequests).toEqual([]);
  expect(violations.filter((violation) => !/script/i.test(violation))).toEqual(
    [],
  );
  await context.close();
});

test("an SVG file is shown in an <img> element on Franca's page", async ({
  page,
}) => {
  const link = await freshLink(page, svg);

  const size = await page.evaluate(async (url) => {
    const image = document.createElement("img");
    image.alt = "";
    image.src = url;
    document.body.append(image);
    await image.decode();
    return { width: image.naturalWidth, height: image.naturalHeight };
  }, link.url);

  expect(size).toEqual({ width: 64, height: 48 });
});

test("a PDF file is sent as a download", async ({ page }) => {
  // The PDF viewer of Chromium does not open a PDF in a sandbox, so PDF files are downloaded and opened in the PC's own
  // PDF reader (docs/decisions/0012-media-sandbox.md).
  const link = await freshLink(page, pdf);
  const answer = await page.request.get(link.url);
  expect(answer.headers()["content-disposition"]).toBe("attachment");
  expect(answer.headers()["content-security-policy"]).toMatch(/^sandbox;/);

  await page.evaluate((url) => {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.textContent = "Open the PDF file";
    document.body.append(anchor);
  }, link.url);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Open the PDF file" }).click(),
  ]);

  expect(await download.failure()).toBeNull();
  // The pipeline drives the browsers in Playwright's container from outside, so the file is saved with saveAs().
  const saved = join(
    mkdtempSync(join(tmpdir(), "franca-download-")),
    "page.pdf",
  );
  await download.saveAs(saved);
  expect(readFileSync(saved, "utf-8")).toBe(PDF);
});
