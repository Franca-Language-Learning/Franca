// Media files through signed links, with range requests (story E04-004). These tests run in Chromium, Firefox and
// WebKit (playwright.config.ts), because the engines differ in how they fetch and seek video.
//
// There is no player screen yet, so the test puts a <video> element on the home page. The video is made by the server's
// test helper (server/tests/media_fixture.py): 60 seconds, red in the first half and blue in the second, padded so that
// the browser fetches later parts with range requests.
import { execFileSync } from "node:child_process";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { signInAsOwner } from "./helpers";

/** Stores the fixture video in the test server's media store, puts it into the active version of the fx pack, and
 * returns its SHA-256. The helper can be run more than once. */
function storeFixtureVideo(): string {
  return execFileSync("uv", ["run", "python", "tests/media_fixture.py"], {
    cwd: "../server",
    env: { ...process.env, PYTHONPATH: "src", FRANCA_DATABASE_PATH: "e2e.db", FRANCA_MEDIA_PATH: "e2e-media" },
    encoding: "utf-8",
  }).trim();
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
async function colourAt(page: Page, seconds: number): Promise<{ time: number; red: number; blue: number }> {
  return page.evaluate(async (target) => {
    const video = document.querySelector("video") as HTMLVideoElement;
    const seeked = new Promise((resolve) => video.addEventListener("seeked", resolve, { once: true }));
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
    const [red, , blue] = context.getImageData(canvas.width / 2, canvas.height / 2, 1, 1).data;
    return { time: video.currentTime, red: red ?? 0, blue: blue ?? 0 };
  }, seconds);
}

let video = "";

test.beforeAll(() => {
  video = storeFixtureVideo();
});

test.beforeEach(async ({ context, page }) => {
  await signInAsOwner(context);
  await page.goto("/");
});

test("a video seeks through its signed link with range requests", async ({ page }) => {
  const link = await freshLink(page, video);
  expect(link.mime).toBe("video/webm");
  const fileAnswers: { status: number; range: string | null }[] = [];
  page.on("response", (response) => {
    if (response.url().includes(`/api/v1/media/${video}?`)) {
      fileAnswers.push({ status: response.status(), range: response.headers()["content-range"] ?? null });
    }
  });

  const duration = await page.evaluate(async (url) => {
    const element = document.createElement("video");
    element.muted = true;
    element.preload = "metadata";
    const loaded = new Promise<void>((resolve, reject) => {
      element.addEventListener("loadedmetadata", () => resolve(), { once: true });
      element.addEventListener("error", () => reject(new Error(`media error ${element.error?.code}`)), { once: true });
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
  // before the seek, so each engine asks for a part that starts later.
  const seen = JSON.stringify(fileAnswers);
  expect(fileAnswers.every((answer) => [0, 200, 206].includes(answer.status)), seen).toBe(true);
  const starts = fileAnswers.map((answer) => Number(/^bytes (\d+)-/.exec(answer.range ?? "")?.[1] ?? -1));
  expect(Math.max(...starts), seen).toBeGreaterThan(0);
});

test("the file route answers ranges, refuses a range outside the file and lets the browser keep the file", async ({ page }) => {
  const link = await freshLink(page, video);
  const part = await page.request.get(link.url, { headers: { Range: "bytes=100-199" } });
  expect(part.status()).toBe(206);
  expect(part.headers()["content-range"]).toBe(`bytes 100-199/${link.byteSize}`);
  expect((await part.body()).length).toBe(100);
  expect(part.headers()["cache-control"]).toMatch(/^private, max-age=\d+$/);

  const outside = await page.request.get(link.url, { headers: { Range: `bytes=${link.byteSize}-` } });
  expect(outside.status()).toBe(416);
  expect(outside.headers()["content-range"]).toBe(`bytes */${link.byteSize}`);

  const changed = await page.request.get(link.url.replace("signature=", "signature=x"));
  expect(changed.status()).toBe(403);
  expect(changed.headers()["cache-control"]).toBe("no-store");
});
