import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { Button as AriaButton } from "react-aria-components";
import { describe, expect, it, vi } from "vitest";
import type { DialogProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { Dialog, Popover, Tabs } from "./index";
import { Screen, text } from "../stories/fixture-screen";

describe("Tabs", () => {
  function Parts({ onSelect = () => {} }: { onSelect?: (id: string) => void }) {
    const [selected, setSelected] = useState<"text" | "words">("text");
    return (
      <Tabs
        label={text("fx.parts")}
        tabs={[
          { id: "text", label: text("fx.text"), panel: <p>Fixture panel one</p> },
          { id: "words", label: text("fx.words"), panel: <p>Fixture panel two</p> },
        ]}
        selected={selected}
        onSelect={(id) => {
          setSelected(id);
          onSelect(id);
        }}
      />
    );
  }

  it("is a tab list named by its label, with the selected tab's panel shown", async () => {
    const onSelect = vi.fn();
    const user = userEvent.setup();
    const { container } = render(<Parts onSelect={onSelect} />, { wrapper: Screen });
    const tablist = screen.getByRole("tablist", { name: "Fixture delen" });
    expect(document.getElementById(tablist.getAttribute("aria-labelledby")!)).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByRole("tab", { name: "Fixture tekst" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Fixture panel one");
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("tab", { name: "Fixture woorden" }));
    expect(onSelect).toHaveBeenCalledWith("words");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Fixture panel two");
  });

  it("moves between the tabs with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<Parts />, { wrapper: Screen });
    await user.click(screen.getByRole("tab", { name: "Fixture tekst" }));
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Fixture woorden" })).toHaveAttribute("aria-selected", "true");
  });

  it("names the tabs in English while the header switch is on", () => {
    render(
      <Screen showAllEnglish>
        <Parts />
      </Screen>,
    );
    const tablist = screen.getByRole("tablist", { name: "Parts" });
    expect(document.getElementById(tablist.getAttribute("aria-labelledby")!)).toHaveAttribute("lang", "en");
    expect(screen.getByRole("tab", { name: "Words" })).toBeInTheDocument();
  });
});

describe("Dialog", () => {
  function Open({ role, onClose }: { role?: DialogProps["role"]; onClose: () => void }) {
    return (
      <Dialog title={text("fx.stop_title")} isOpen onClose={onClose} role={role}>
        <p>Fixture body</p>
        <AriaButton onPress={onClose}>Fixture close</AriaButton>
      </Dialog>
    );
  }

  it("is a modal dialog named by its title, with the title's EN mark, and closes with Escape", async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<Open onClose={onClose} />, { wrapper: Screen });
    const dialog = screen.getByRole("dialog", { name: "Fixture stoppen?" });
    expect(dialog).toHaveTextContent("Fixture body");
    expect(screen.getByRole("button", { name: "EN, English for: Fixture stoppen?" })).toBeInTheDocument();
    await expectNoAxeViolations(document.body);
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("as an alert dialog, is not closed with Escape, so the learner answers it", async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<Open role="alertdialog" onClose={onClose} />, { wrapper: Screen });
    expect(screen.getByRole("alertdialog", { name: "Fixture stoppen?" })).toBeInTheDocument();
    await expectNoAxeViolations(document.body);
    await user.keyboard("{Escape}");
    expect(onClose).not.toHaveBeenCalled();
  });

  it("closes with a click outside it, and as an alert dialog, stays open after a click outside it", async () => {
    const user = userEvent.setup();
    for (const [role, closes] of [["dialog", true], ["alertdialog", false]] as const) {
      const onClose = vi.fn();
      const { unmount } = render(<Open role={role} onClose={onClose} />, { wrapper: Screen });
      await user.click(document.querySelector(".dialog-overlay")!);
      expect(onClose, role).toHaveBeenCalledTimes(closes ? 1 : 0);
      unmount();
    }
  });

  it("is not shown while isOpen is false", () => {
    render(
      <Dialog title={text("fx.stop_title")} isOpen={false} onClose={() => {}}>
        <p>Fixture body</p>
      </Dialog>,
      { wrapper: Screen },
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("Popover", () => {
  it("opens a panel named by its label when the trigger is pressed, and closes it with Escape", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Popover trigger={<AriaButton>fixtuurwoord</AriaButton>} label={text("fx.word_card")}>
        <p>Fixture card</p>
      </Popover>,
      { wrapper: Screen },
    );
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "fixtuurwoord" }));
    const card = screen.getByRole("dialog", { name: "Fixture woordkaart" });
    expect(card).toHaveTextContent("Fixture card");
    expect(document.getElementById(card.getAttribute("aria-labelledby")!)).toHaveAttribute("lang", FIXTURE_LANG);
    await expectNoAxeViolations(document.body);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
