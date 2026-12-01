import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { ContentTextProps, EnMarkSetting } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { ContentText, EnglishLayerProvider, EnglishSwitch } from "./index";

const LABEL: ContentTextProps = { text: { tl: "Fixture label", en: "Fixture label in English" }, kind: "label", lang: FIXTURE_LANG, role: "content" };
const SENTENCE: ContentTextProps = { text: { tl: "Fixture zin.", en: "Fixture sentence in English." }, kind: "sentence", lang: FIXTURE_LANG, role: "content" };
const SWITCH_NAME = { tl: "Fixture alles Engels", en: "English for everything" };

/** A screen with the header switch, as the app will have it, with the switch's state kept here. */
function Screen({ setting = "everywhere", children }: { setting?: EnMarkSetting; children: ReactNode }) {
  const [showAllEnglish, setShowAllEnglish] = useState(false);
  return (
    <EnglishLayerProvider enMarkSetting={setting} showAllEnglish={showAllEnglish} onShowAllEnglishChange={setShowAllEnglish}>
      <header>
        <EnglishSwitch name={SWITCH_NAME} lang={FIXTURE_LANG} />
      </header>
      <main>{children}</main>
    </EnglishLayerProvider>
  );
}

const mark = (tl: string) => screen.getByRole("button", { name: `EN, English for: ${tl}` });

describe("ContentText", () => {
  it("shows the course-language text with its lang attribute and an EN mark, and no English yet", async () => {
    const { container } = render(<ContentText {...SENTENCE} />);

    expect(screen.getByText("Fixture zin.")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(mark("Fixture zin.")).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByText("Fixture sentence in English.")).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("puts the English in place of a label when its mark is pressed, and the label back when it is pressed again", async () => {
    const user = userEvent.setup();
    const { container } = render(<ContentText {...LABEL} />);

    await user.click(mark("Fixture label"));
    expect(screen.queryByText("Fixture label")).toBeNull();
    expect(screen.getByText("Fixture label in English")).toHaveAttribute("lang", "en");
    expect(mark("Fixture label")).toHaveAttribute("aria-pressed", "true");
    await expectNoAxeViolations(container);

    await user.click(mark("Fixture label"));
    expect(screen.getByText("Fixture label")).toBeInTheDocument();
    expect(screen.queryByText("Fixture label in English")).toBeNull();
  });

  it("shows the English under a sentence when its mark is pressed, and keeps the sentence", async () => {
    const user = userEvent.setup();
    const { container } = render(<ContentText {...SENTENCE} />);

    await user.click(mark("Fixture zin."));
    const english = screen.getByText("Fixture sentence in English.");
    expect(english).toHaveAttribute("lang", "en");
    expect(screen.getByText("Fixture zin.")).toBeInTheDocument();
    // Under the sentence: after the sentence and its mark in the reading order.
    expect(mark("Fixture zin.").compareDocumentPosition(english) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await expectNoAxeViolations(container);
  });

  it("has no mark when the pack has no English for the text", () => {
    render(<ContentText text={{ tl: "Fixture zonder Engels" }} kind="label" lang={FIXTURE_LANG} />);
    expect(screen.getByText("Fixture zonder Engels")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("has marks on lesson content alone with the setting content_only, and no marks with nowhere", () => {
    const both = (
      <>
        <ContentText {...LABEL} role="content" />
        <ContentText text={{ tl: "Fixture menu", en: "Fixture menu in English" }} kind="label" lang={FIXTURE_LANG} role="interface" />
      </>
    );
    const { unmount } = render(<Screen setting="content_only">{both}</Screen>);
    expect(mark("Fixture label")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "EN, English for: Fixture menu" })).toBeNull();
    unmount();

    render(<Screen setting="nowhere">{both}</Screen>);
    expect(screen.queryAllByRole("button", { name: /^EN, / })).toEqual([]);
  });

  it("shows the English of every element when the header switch is on, with each mark pressed and not pressable", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Screen>
        <ContentText {...LABEL} />
        <ContentText {...SENTENCE} />
      </Screen>,
    );

    await user.click(screen.getByRole("switch", { name: "Fixture alles Engels" }));

    expect(screen.getByText("Fixture label in English")).toBeInTheDocument();
    expect(screen.getByText("Fixture zin.")).toBeInTheDocument();
    expect(screen.getByText("Fixture sentence in English.")).toBeInTheDocument();
    for (const name of ["Fixture label", "Fixture zin."]) {
      expect(mark(name)).toHaveAttribute("aria-pressed", "true");
      expect(mark(name)).toBeDisabled();
    }
    await expectNoAxeViolations(container);

    await user.click(screen.getByRole("switch", { name: "English for everything" }));
    expect(screen.queryByText("Fixture label in English")).toBeNull();
    expect(screen.queryByText("Fixture sentence in English.")).toBeNull();
  });

  it("keeps a mark that was pressed before the header switch was turned on and off", async () => {
    const user = userEvent.setup();
    render(
      <Screen>
        <ContentText {...SENTENCE} />
      </Screen>,
    );
    await user.click(mark("Fixture zin."));
    await user.click(screen.getByRole("switch", { name: "Fixture alles Engels" }));
    await user.click(screen.getByRole("switch", { name: "English for everything" }));
    expect(screen.getByText("Fixture sentence in English.")).toBeInTheDocument();
  });

  it("shows the English with the header switch on when the learner's setting is nowhere", async () => {
    const user = userEvent.setup();
    render(
      <Screen setting="nowhere">
        <ContentText {...LABEL} />
        <ContentText {...SENTENCE} />
      </Screen>,
    );
    await user.click(screen.getByRole("switch", { name: "Fixture alles Engels" }));
    expect(screen.getByText("Fixture label in English")).toHaveAttribute("lang", "en");
    expect(screen.getByText("Fixture sentence in English.")).toHaveAttribute("lang", "en");
  });

  it("makes the words that have a word card into buttons that pass the word's item key", async () => {
    const user = userEvent.setup();
    const onWordPress = vi.fn();
    const { container } = render(
      <ContentText {...SENTENCE} tappableWords={[{ start: 8, end: 11, itemKey: "fx:zin" }]} onWordPress={onWordPress} />,
    );

    await user.click(screen.getByRole("button", { name: "zin" }));
    expect(onWordPress).toHaveBeenCalledWith("fx:zin");
    expect(container.querySelector(`[lang="${FIXTURE_LANG}"]`)).toHaveTextContent("Fixture zin.");
    await expectNoAxeViolations(container);
  });

  it("puts no style attribute on its elements, because the Content-Security-Policy has no 'unsafe-inline' for styles", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Screen>
        <ContentText {...LABEL} />
        <ContentText {...SENTENCE} tappableWords={[{ start: 8, end: 11, itemKey: "fx:zin" }]} onWordPress={() => {}} />
      </Screen>,
    );
    await user.click(mark("Fixture zin."));
    expect(container.querySelector("main [style]")).toBeNull();
  });
});

describe("EN marks with the keyboard", () => {
  function ThreeTexts() {
    return (
      <Screen>
        <button type="button">Before</button>
        <ContentText {...LABEL} />
        <ContentText text={{ tl: "Fixture menu", en: "Fixture menu in English" }} kind="label" lang={FIXTURE_LANG} role="interface" enMark="faded" />
        <ContentText {...SENTENCE} />
        <ContentText text={{ tl: "Fixture derde.", en: "Fixture third in English." }} kind="sentence" lang={FIXTURE_LANG} role="content" />
        <button type="button">After</button>
      </Screen>
    );
  }

  it("makes the marks on a screen one Tab stop, moved between with the arrow keys, Home and End", async () => {
    const user = userEvent.setup();
    render(<ThreeTexts />);

    screen.getByRole("button", { name: "Before" }).focus();
    await user.tab();
    expect(mark("Fixture label")).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "After" })).toHaveFocus();

    await user.tab({ shift: true });
    expect(mark("Fixture label")).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(mark("Fixture zin.")).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(mark("Fixture derde.")).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(mark("Fixture derde.")).toHaveFocus();
    await user.keyboard("{Home}");
    expect(mark("Fixture label")).toHaveFocus();
    await user.keyboard("{End}");
    expect(mark("Fixture derde.")).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(mark("Fixture zin.")).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(mark("Fixture label")).toHaveFocus();
  });

  it("comes back to the mark the learner left when Tab returns to the marks", async () => {
    const user = userEvent.setup();
    render(<ThreeTexts />);

    mark("Fixture label").focus();
    await user.keyboard("{ArrowRight}");
    await user.tab();
    expect(screen.getByRole("button", { name: "After" })).toHaveFocus();
    await user.tab({ shift: true });
    expect(mark("Fixture zin.")).toHaveFocus();
  });

  it("toggles the English with Space and Enter", async () => {
    const user = userEvent.setup();
    render(<ThreeTexts />);

    mark("Fixture zin.").focus();
    await user.keyboard(" ");
    expect(screen.getByText("Fixture sentence in English.")).toBeInTheDocument();
    await user.keyboard("{Enter}");
    expect(screen.queryByText("Fixture sentence in English.")).toBeNull();
  });

  it("leaves a faded mark out of the Tab order and the arrow keys, and lets it be pressed with the pointer", async () => {
    const user = userEvent.setup();
    render(<ThreeTexts />);

    const faded = mark("Fixture menu");
    expect(faded).toHaveAttribute("tabindex", "-1");
    mark("Fixture label").focus();
    await user.keyboard("{ArrowRight}");
    expect(faded).not.toHaveFocus();

    await user.click(faded);
    expect(screen.getByText("Fixture menu in English")).toBeInTheDocument();
  });

  it("leaves the arrow keys with Alt, Ctrl, Meta or Shift to the browser, such as Alt+Left for Back", async () => {
    const user = userEvent.setup();
    render(<ThreeTexts />);
    const first = mark("Fixture label");
    first.focus();
    const prevented: boolean[] = [];
    const listener = (event: KeyboardEvent) => prevented.push(event.defaultPrevented);
    window.addEventListener("keydown", listener);
    try {
      for (const modifier of ["Alt", "Control", "Meta", "Shift"]) {
        await user.keyboard(`{${modifier}>}{ArrowRight}{End}{/${modifier}}`);
        expect(first).toHaveFocus();
      }
    } finally {
      window.removeEventListener("keydown", listener);
    }
    expect(prevented).not.toContain(true);
  });

  it("keeps the marks in page order when a mark appears above the others later", async () => {
    const user = userEvent.setup();
    function TextAppearsAbove() {
      const [shown, setShown] = useState(false);
      return (
        <Screen>
          <button type="button" onClick={() => setShown(true)}>
            Show
          </button>
          {shown && <ContentText text={{ tl: "Fixture boven", en: "Fixture above in English" }} kind="label" lang={FIXTURE_LANG} role="content" />}
          <ContentText {...LABEL} />
          <ContentText {...SENTENCE} />
        </Screen>
      );
    }
    render(<TextAppearsAbove />);

    await user.click(screen.getByRole("button", { name: "Show" }));
    screen.getByRole("button", { name: "Show" }).focus();
    await user.tab();
    expect(mark("Fixture boven")).toHaveFocus();
    await user.keyboard("{End}{Home}");
    expect(mark("Fixture boven")).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(mark("Fixture label")).toHaveFocus();
  });

  it("swaps the arrow keys for a language written right to left", async () => {
    const user = userEvent.setup();
    document.documentElement.dir = "rtl";
    try {
      render(<ThreeTexts />);
      mark("Fixture label").focus();
      await user.keyboard("{ArrowLeft}");
      expect(mark("Fixture zin.")).toHaveFocus();
      await user.keyboard("{ArrowRight}");
      expect(mark("Fixture label")).toHaveFocus();
    } finally {
      document.documentElement.dir = "";
    }
  });
});
