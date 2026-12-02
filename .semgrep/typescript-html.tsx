// Test cases for typescript-html.yaml, run with semgrep --test (see tools/run-semgrep.sh).
import React from "react";

export function examples(element: HTMLElement, text: string): React.ReactElement {
  // ruleid: franca.typescript.inner-html
  element.innerHTML = text;
  // ruleid: franca.typescript.inner-html
  element.outerHTML = `<p>${text}</p>`;
  // ruleid: franca.typescript.inner-html
  element.insertAdjacentHTML("beforeend", text);
  // ruleid: franca.typescript.inner-html
  document.write(text);
  // ruleid: franca.typescript.inner-html
  element["innerHTML"] = text;
  // ruleid: franca.typescript.inner-html
  element["outerHTML"] = text;
  // ruleid: franca.typescript.inner-html
  (element as HTMLIFrameElement).srcdoc = text;

  // ok: franca.typescript.inner-html
  element.textContent = text;
  // ok: franca.typescript.inner-html
  element.replaceChildren();

  // ruleid: franca.typescript.html-parser
  new DOMParser().parseFromString(text, "text/html");
  // ruleid: franca.typescript.html-parser
  document.createRange().createContextualFragment(text);
  // ruleid: franca.typescript.html-parser
  element.setHTMLUnsafe(text);
  // ruleid: franca.typescript.html-parser
  Document.parseHTMLUnsafe(text);
  // ruleid: franca.typescript.html-parser
  window.Document.parseHTMLUnsafe(text);
  // ruleid: franca.typescript.html-parser
  window.trustedTypes.createPolicy("another", { createHTML: (input: string) => input });
  // ok: franca.typescript.html-parser
  JSON.parse(text);

  // ruleid: franca.typescript.dangerously-set-inner-html
  const props = { dangerouslySetInnerHTML: { __html: text } };
  // ruleid: franca.typescript.dangerously-set-inner-html
  React.createElement("div", { dangerouslySetInnerHTML: { __html: text } });
  // ruleid: franca.typescript.dangerously-set-inner-html
  const paragraph = <p dangerouslySetInnerHTML={{ __html: text }} />;
  // ok: franca.typescript.dangerously-set-inner-html
  const safe = <p>{text}</p>;
  return (
    <div {...props}>
      {paragraph}
      {safe}
    </div>
  );
}
