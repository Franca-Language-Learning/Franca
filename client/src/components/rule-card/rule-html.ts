// The HTML of a rule card from the API, turned into elements of the page (story E15-004, decision record 0009).
//
// The pack builder renders the Markdown of a rule card to HTML and cleans it with nh3 when the pack is built, and the
// server sends that HTML as it is. The Content-Security-Policy has require-trusted-types-for 'script', so the browser
// refuses an HTML string in an HTML parser. The HTML is parsed here through the Trusted Types policy named in the
// Caddyfile, which is used for nothing else.
//
// The HTML is cleaned again in the browser, with the lists of the pack builder. The policy passes the string on
// unchanged, and its result goes to DOMParser and nowhere else. A document made by DOMParser has no browsing context,
// so its scripts are not run, its pictures are not loaded and its event handlers are not called. The allowed elements
// of that document are then made again in the page's own document, with their allowed attributes and their text. No
// parsed node is put into the page, and no HTML string reaches an element of the page. If the pack builder's cleaning
// has a fault, or a pack file was changed after it was built, there is still no script in the page.

/** The name of the Trusted Types policy, which is the one name in trusted-types in infra/caddy/Caddyfile. */
export const RULE_CARD_POLICY = "franca-rule-card";

const XHTML = "http://www.w3.org/1999/xhtml";

/** The elements that the pack builder allows (contracts/openapi.yaml, Explanation.bodyEnHtml), apart from headings. */
const ALLOWED = new Set(["p", "br", "em", "strong", "code", "pre", "blockquote", "ul", "ol", "li", "a", "hr"]);
const HEADING = /^h([3-6])$/;
/**
 * The headings of a section are moved two levels down. The pack builder allows h3 to h6, and the name of a section is
 * an h4 on the card, so a section's h3 becomes an h5. Levels below h6 become h6.
 */
const HEADING_SHIFT = 2;
/** Elements that are left out with their content, because their content is code, styles or markup and not text. */
const LEFT_OUT_WITH_CONTENT = new Set(["script", "style", "template", "noscript", "iframe", "object", "embed", "textarea", "select", "noembed", "noframes", "xmp", "title"]);
/** A list's start number: an integer of at most nine digits. */
const LIST_START = /^-?\d{1,9}$/;
/** The links of a rule card have this rel, as the pack builder writes them. */
const LINK_REL = "noopener noreferrer";

/** The part of the Trusted Types API that is used here. Browsers without it have no Trusted Types to enforce. */
interface HtmlPolicy {
  createHTML(input: string): unknown;
}
interface HtmlPolicyFactory {
  createPolicy(name: string, rules: { createHTML: (input: string) => string }): HtmlPolicy;
}

/** The policy, made the first time it is needed. A name can be made into a policy once on a page. null without Trusted Types. */
let policy: HtmlPolicy | null | undefined;

function htmlPolicy(): HtmlPolicy | null {
  if (policy === undefined) {
    const factory = (globalThis as { trustedTypes?: HtmlPolicyFactory }).trustedTypes;
    policy = factory ? factory.createPolicy(RULE_CARD_POLICY, { createHTML: (input) => input }) : null;
  }
  return policy;
}

/** The address of a link when it is an absolute https: address, which is the one kind the pack builder keeps. */
function httpsAddress(href: string | null): string | null {
  if (href === null || !URL.canParse(href)) return null;
  const address = new URL(href);
  return address.protocol === "https:" ? address.href : null;
}

/** The name of the element that an allowed parsed element becomes in the page, or null when it is not allowed. */
function elementName(element: Element): string | null {
  const name = element.localName;
  if (ALLOWED.has(name)) return name;
  const heading = HEADING.exec(name);
  return heading ? `h${Math.min(6, Number(heading[1]) + HEADING_SHIFT)}` : null;
}

function copyChildren(from: Node, to: Node, page: Document): void {
  for (const child of from.childNodes) {
    if (child.nodeType === Node.TEXT_NODE) to.appendChild(page.createTextNode(child.nodeValue ?? ""));
    else if (child.nodeType === Node.ELEMENT_NODE) copyElement(child as Element, to, page);
    // Comments and the other kinds of node are left out.
  }
}

/**
 * Copies a parsed element into the page. An allowed element is made again with its allowed attributes. Another
 * element is left out, and its text is kept unless its content is code. Elements of SVG and MathML are left out with
 * their content.
 */
function copyElement(element: Element, to: Node, page: Document): void {
  if (element.namespaceURI !== XHTML || LEFT_OUT_WITH_CONTENT.has(element.localName)) return;
  const name = elementName(element);
  const href = name === "a" ? httpsAddress(element.getAttribute("href")) : null;
  if (name === null || (name === "a" && href === null)) {
    copyChildren(element, to, page);
    return;
  }
  const copy = page.createElement(name);
  if (href !== null) {
    copy.setAttribute("href", href);
    copy.setAttribute("rel", LINK_REL);
  }
  const start = name === "ol" ? element.getAttribute("start") : null;
  if (start !== null && LIST_START.test(start)) copy.setAttribute("start", start);
  copyChildren(element, copy, page);
  to.appendChild(copy);
}

/**
 * The rule-card HTML as a fragment of the page's document, with the elements and attributes that the pack builder
 * allows and nothing else. A link keeps an https: address and has rel="noopener noreferrer".
 */
export function ruleHtmlFragment(html: string, page: Document = document): DocumentFragment {
  const trusted = htmlPolicy();
  // DOMParser takes TrustedHTML where the browser has Trusted Types. The DOM types of TypeScript have no TrustedHTML.
  const parsed = new DOMParser().parseFromString((trusted ? trusted.createHTML(html) : html) as string, "text/html");
  const fragment = page.createDocumentFragment();
  copyChildren(parsed.body, fragment, page);
  return fragment;
}
