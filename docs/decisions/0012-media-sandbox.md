---
status: accepted
date: 2026-12-02
decision-makers: lead session
---

# A sandbox for media files, and PDF files as downloads

This record is for story E01-026. The lead session accepted it on 2 December 2026.

## Context and problem statement

The media files of a pack are served by the route `getMediaFile` under `/api/v1/media/`, on Franca's own address (story E04-004). A pack can have SVG pictures and PDF files. An SVG file is a document that can have scripts and event handlers in it, and a PDF file can have scripts that a PDF viewer may run. If a learner opens such a file through its link, the file is a page on Franca's origin. Code in it could then use the learner's session and call the API.

The general Content-Security-Policy of Caddy (story E02-004) already refuses inline scripts, but it allows scripts from Franca's own origin. How are media files served so that a script in one of them has no access to the learner's session?

## Considered options

- A sandbox Content-Security-Policy for the answers of the media route, with PDF files sent as downloads. This is the option chosen.
- SVG and PDF files sent as downloads, with the general policy for the other media files.
- A sandbox for all media files, with `allow-scripts` for PDF files so that the browser's viewer can run.
- Media files served from another address, so that they are not on Franca's origin.

## Decision outcome

### The media policy

Caddy sends this Content-Security-Policy with the answers of the media route, in place of the general one:

```
sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; frame-ancestors 'none'
```

The policy is in the `(media_headers)` snippet of `infra/caddy/Caddyfile`. The other security headers, `X-Content-Type-Options: nosniff` among them, are sent as before.

- With `sandbox` and no `allow-` flags, a media file that is opened on its own is shown in a sandbox. Its scripts and event handlers are not run, and its origin is opaque, so it is not Franca's origin and the learner's session cannot be used from it. Forms and pop-ups are refused too.
- With `default-src 'none'`, nothing can be loaded by the file, apart from pictures. Pictures may be in `data:` addresses, which is how an SVG file can have pictures inside it. They may also come from Franca's origin, because Firefox loads `/favicon.ico` for a file that is opened on its own and checks that request against `img-src`. Inline styles are allowed, because SVG files use them for their look. A style cannot run code.
- The session cookie is `SameSite=Strict`, and a request from a sandboxed document is not from Franca's origin, so the cookie is not sent with it. A picture from Franca's origin can therefore come from the routes that need no session, and not from the media route. The first version of this record also had `'self'` in `media-src`. It was taken out after the independent review of pull request #90, because it gave a media document nothing (see the consequences).
- With `frame-ancestors 'none'`, a media file cannot be shown in a frame, which is the rule of `X-Frame-Options: DENY` as well.

The policy applies to the media file as a document. When Franca's own page uses the file in an `<img>`, `<audio>` or `<video>` element, the file's policy is not used, and the file is shown or played as before. An SVG file in an `<img>` element runs no script in any browser.

### PDF files as downloads

PDF files are sent with `Content-Disposition: attachment`, so the browser saves the file, and the learner opens it in the PC's own PDF reader, outside the browser and outside Franca's origin. The PDF viewer of Chromium is not shown in a sandboxed document, and there is no sandbox flag that allows it. A sandbox with `allow-scripts` would therefore not help in Chromium, and it would let the scripts of SVG files run if it were in the policy for all media files.

The header is added when the answer from the app has the Content-Type `application/pdf`. The sandbox applies to PDF files as well, so a PDF file with another Content-Type is still in a sandbox.

If Franca shows PDF files on its own pages later, it can read them with `fetch` and show them with a viewer that is part of the client, such as PDF.js. The download header does not affect `fetch`.

### Why the other options were not chosen

- If SVG and PDF files alone were downloads, the other media files would have the general policy, and an SVG picture could no longer be opened in a tab.
- A sandbox with `allow-scripts` for PDF files is explained above.
- Another address for media files would need a second name on the tailnet and a second certificate, which is more work on the owner's PC for the same protection.

### Consequences

- An audio or video file that is opened in a tab of its own may not play. In Chromium, a video opened in this way under the policy is not loaded, and it was not loaded with any `media-src` either, so the sandbox is the reason. On Franca's pages, audio and video are played in `<audio>` and `<video>` elements, where the file's policy is not used.
- The media policy replaces the general one because of the order of Caddy's header directives. A header directive with a path is put before one without, and of two deferred header directives, the headers of the first one are written last. The snippet is therefore imported next to the security headers in `(franca)`, and not in the handle block for `/api`. It is imported in `handle_errors` as well, so that an error that Caddy writes on the media route, such as a 502 while the app restarts, has the media policy too. The path is written in both header directives, because a named matcher cannot be defined in both places. `infra/tests/test_security_headers.py` checks the snippet and where it is imported. `infra/tests/test-bundle.sh` checks the headers of the media route on the running bundle with `security_headers.py --media`.
- The header blocks were checked with Caddy 2.11.9 and a stand-in for the app. On the media route, there was one Content-Security-Policy, the media policy, in the answers of the app (200, 206, 403, 404, 416 and the answer to HEAD) and in Caddy's own 502. On other paths, `/api/v1/health` among them, the general policy is sent. The PDF header has no file name, so no text from a pack is written into it.
- In the browser tests, the preview server sends the same headers (`client/build/security-headers.ts`). It reads the snippet, and so does `infra/tests/security_headers.py`. Both refuse a line of a form they do not know, so that the two cannot send different headers.
- `client/e2e/media.spec.ts` opens SVG files with code in them through their links and checks that no code ran and that the page's origin is opaque. The first file has a script and an event handler. In the second there is a link to a `javascript:` address, and HTML in a `foreignObject`. The third is stored as a PNG picture. The tests also check that an SVG file is shown in an `<img>` element and that a PDF file is downloaded. An audio file is played and sought in an `<audio>` element on Franca's page. The tests are run in the three browser engines of `client/playwright.config.ts`.

## More information

- Story E02-004: the security headers.
- Story E04-004: the media store and the media route.
- `infra/caddy/Caddyfile`: the `(media_headers)` snippet.
