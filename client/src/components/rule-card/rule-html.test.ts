import fc from "fast-check";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RULE_CARD_POLICY, ruleHtmlFragment } from "./rule-html";

/** The fragment as HTML text, for comparing in the tests. */
function cleaned(html: string): string {
  const holder = document.createElement("div");
  holder.append(ruleHtmlFragment(html));
  return holder.innerHTML;
}

const ALLOWED_ELEMENTS = new Set(["p", "br", "em", "strong", "code", "pre", "blockquote", "ul", "ol", "li", "a", "hr", "h5", "h6"]);
const ALLOWED_ATTRIBUTES: Readonly<Record<string, readonly string[]>> = { a: ["href", "rel"], ol: ["start"] };

describe("ruleHtmlFragment", () => {
  it("keeps the elements and attributes that the pack builder allows", () => {
    const html =
      '<p>One <em>two</em> <strong>three</strong> <code>four</code><br></p><pre>five</pre><blockquote><p>six</p></blockquote>' +
      '<ul><li>seven</li></ul><ol start="3"><li>eight</li></ol><hr><p><a href="https://example.org/rule" rel="noopener noreferrer">nine</a></p>';

    expect(cleaned(html)).toBe(
      '<p>One <em>two</em> <strong>three</strong> <code>four</code><br></p><pre>five</pre><blockquote><p>six</p></blockquote>' +
        '<ul><li>seven</li></ul><ol start="3"><li>eight</li></ol><hr><p><a href="https://example.org/rule" rel="noopener noreferrer">nine</a></p>',
    );
  });

  it("puts the headings of a section two levels down, under the h4 of the section's name, and no lower than h6", () => {
    expect(cleaned("<h3>a</h3><h4>b</h4><h5>c</h5><h6>d</h6>")).toBe("<h5>a</h5><h6>b</h6><h6>c</h6><h6>d</h6>");
  });

  it("leaves out scripts, styles and other elements whose content is not text, with their content", () => {
    const html =
      "<p>kept</p><script>alert(1)</script><style>p { color: red }</style><template><p>x</p></template><noscript>y</noscript>" +
      "<iframe src='https://example.org'></iframe><object data='x'></object><textarea>z</textarea><svg><text>w</text></svg><math><mi>v</mi></math>";

    expect(cleaned(html)).toBe("<p>kept</p>");
  });

  it("keeps the text of other elements that are not allowed, without the elements", () => {
    expect(cleaned('<div class="x"><p>One <span style="color: red">two</span> <u>three</u></p></div><img src="x" alt="picture">')).toBe("<p>One two three</p>");
  });

  it("leaves out attributes that are not allowed, such as event handlers, styles, classes and ids", () => {
    expect(cleaned('<p onclick="alert(1)" style="color: red" class="x" id="y" title="t">text</p><ol start="2" type="a" reversed><li>i</li></ol>')).toBe(
      '<p>text</p><ol start="2"><li>i</li></ol>',
    );
  });

  it("keeps a link with an https: address, with rel noopener noreferrer, and no other attribute", () => {
    expect(cleaned('<a href="https://example.org/a?b=c#d" target="_blank" rel="opener" onclick="x()">link</a>')).toBe(
      '<a href="https://example.org/a?b=c#d" rel="noopener noreferrer">link</a>',
    );
  });

  it.each([
    ["javascript:alert(1)"],
    [" javascript:alert(1)"],
    ["JaVaScRiPt:alert(1)"],
    ["data:text/html,<script>alert(1)</script>"],
    ["http://example.org"],
    ["/relative/path"],
    ["#part"],
    ["vbscript:x"],
    [""],
  ])("keeps the text of a link to %j, without the link", (href) => {
    expect(cleaned(`<p><a href="${href.replaceAll('"', "&quot;")}">text</a></p>`)).toBe("<p>text</p>");
  });

  it("keeps the text of a link with no address, without the link", () => {
    expect(cleaned("<p><a>text</a></p>")).toBe("<p>text</p>");
  });

  it.each([["x"], ["1.5"], ["1e3"], ["12345678901"]])("leaves out a start of %j on a list", (start) => {
    expect(cleaned(`<ol start="${start}"><li>i</li></ol>`)).toBe("<ol><li>i</li></ol>");
  });

  it("leaves out comments, and keeps text with markup characters as text", () => {
    expect(cleaned("<p>a<!-- comment -->b &lt;script&gt;c</p>")).toBe("<p>ab &lt;script&gt;c</p>");
  });

  it("leaves out what the parser puts in the head", () => {
    expect(cleaned("<title>t</title><meta http-equiv='refresh' content='0'><base href='https://example.org'><p>kept</p>")).toBe("<p>kept</p>");
  });

  it("gives elements made in the page's own document", () => {
    const fragment = ruleHtmlFragment("<p>text</p>");

    expect(fragment.ownerDocument).toBe(document);
    expect(fragment.firstElementChild?.ownerDocument).toBe(document);
  });

  it("has only allowed elements and attributes and safe addresses, whatever the HTML", () => {
    const piece = fc.oneof(
      fc.constantFrom(
        "<p>",
        "</p>",
        "<a href='javascript:alert(1)'>",
        "<a href='https://example.org'>",
        "</a>",
        "<script>",
        "</script>",
        "<img src=x onerror=alert(1)>",
        "<svg><a href='javascript:x'>",
        "<ol start=2 onclick=x>",
        "<h3>",
        "<!--",
        "-->",
        "<style>",
        "<div style='x'>",
        "<template>",
        "<math><mi>",
        "<table><tr><td>",
        "<![CDATA[",
        "]]>",
        "&lt;",
        '"',
        "'",
      ),
      fc.string({ maxLength: 8 }),
    );
    fc.assert(
      fc.property(fc.array(piece, { maxLength: 40, size: "max" }), (pieces) => {
        const holder = document.createElement("div");
        holder.append(ruleHtmlFragment(pieces.join("")));
        for (const element of holder.querySelectorAll("*")) {
          const name = element.localName;
          expect(ALLOWED_ELEMENTS.has(name), name).toBe(true);
          expect(element.namespaceURI).toBe("http://www.w3.org/1999/xhtml");
          for (const attribute of element.getAttributeNames()) expect(ALLOWED_ATTRIBUTES[name] ?? [], `${name} ${attribute}`).toContain(attribute);
          if (name === "a") expect(element.getAttribute("href")).toMatch(/^https:\/\//);
        }
      }),
    );
  });
});

describe("the Trusted Types policy of the rule card", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it("is made once, under its own name, and its HTML is what the parser gets", async () => {
    const made: { name: string; createHTML: (input: string) => string }[] = [];
    vi.stubGlobal("trustedTypes", {
      createPolicy: (name: string, rules: { createHTML: (input: string) => string }) => {
        made.push({ name, createHTML: rules.createHTML });
        return { createHTML: (input: string) => ({ toString: () => rules.createHTML(input) }) };
      },
    });
    const parse = vi.spyOn(DOMParser.prototype, "parseFromString");
    vi.resetModules();
    const module = await import("./rule-html");

    module.ruleHtmlFragment("<p>one</p>");
    module.ruleHtmlFragment("<p>two</p>");

    expect(made.map((policy) => policy.name)).toEqual([RULE_CARD_POLICY]);
    expect(parse).toHaveBeenCalledTimes(2);
    expect(String(parse.mock.calls[1]?.[0])).toBe("<p>two</p>");
    expect(typeof parse.mock.calls[1]?.[0]).toBe("object");
  });
});
