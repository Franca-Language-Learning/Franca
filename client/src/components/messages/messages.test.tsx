import { render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import type { MessageKey } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { type MessageCatalogue, MessagesProvider, Text, useMessage } from "./index";

const key = (name: string) => name as MessageKey;

const CATALOGUE: MessageCatalogue = {
  lang: FIXTURE_LANG,
  courseLanguage: { "fx.greeting": "Fixture hallo {name}", "fx.title": "Fixture titel" },
  english: { "fx.greeting": "Hello {name}", "fx.title": "Fixture title", "fx.english_only": "Only in English" },
};

function withCatalogue({ children }: { children: ReactNode }) {
  return <MessagesProvider catalogue={CATALOGUE}>{children}</MessagesProvider>;
}

describe("useMessage", () => {
  it("gives a message in the course language and in English, with the values filled in", () => {
    const { result } = renderHook(() => useMessage({ messageKey: key("fx.greeting"), values: { name: "Sam" } }), { wrapper: withCatalogue });
    expect(result.current).toEqual({ tl: "Fixture hallo Sam", en: "Hello Sam", lang: FIXTURE_LANG });
  });

  it("gives null for the course language when the catalogue has the message in English only", () => {
    const { result } = renderHook(() => useMessage({ messageKey: key("fx.english_only") }), { wrapper: withCatalogue });
    expect(result.current.tl).toBeNull();
    expect(result.current.en).toBe("Only in English");
  });

  it("refuses a key that has no English, so a missing message is found in the tests", () => {
    expect(() => renderHook(() => useMessage({ messageKey: key("fx.missing") }), { wrapper: withCatalogue })).toThrow("fx.missing");
  });

  it("has the component library's own English outside a provider", () => {
    const { result } = renderHook(() => useMessage({ messageKey: key("control.opens_in_new_tab") }));
    expect(result.current).toEqual({ tl: null, en: "opens in a new tab", lang: "en" });
  });
});

describe("Text", () => {
  it("is interface text in the course language with its EN mark, and shows its English in place of a label", async () => {
    const user = userEvent.setup();
    const { container } = render(<Text messageKey={key("fx.title")} kind="label" />, { wrapper: withCatalogue });
    expect(screen.getByText("Fixture titel")).toHaveAttribute("lang", FIXTURE_LANG);
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture titel" }));
    expect(screen.getByText("Fixture title")).toHaveAttribute("lang", "en");
    await expectNoAxeViolations(container);
  });

  it("is shown in English, with no mark, when the course language has no text for the key", () => {
    render(<Text messageKey={key("fx.english_only")} kind="sentence" />, { wrapper: withCatalogue });
    expect(screen.getByText("Only in English")).toHaveAttribute("lang", "en");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("has no mark on interface text when the learner's setting is content_only", () => {
    render(
      <MessagesProvider catalogue={CATALOGUE}>
        <EnglishLayerProvider enMarkSetting="content_only" showAllEnglish={false} onShowAllEnglishChange={() => {}}>
          <Text messageKey={key("fx.title")} kind="label" />
          <Text messageKey={key("fx.greeting")} values={{ name: "Sam" }} kind="sentence" role="content" />
        </EnglishLayerProvider>
      </MessagesProvider>,
    );
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(screen.getByRole("button")).toHaveAccessibleName("EN, English for: Fixture hallo Sam");
  });
});
