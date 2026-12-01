import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { Button, Link } from "./index";
import { Screen, text } from "../stories/fixture-screen";

describe("Button", () => {
  it("is named by its label in the course language, with its EN mark beside it and not inside it", async () => {
    const onPress = vi.fn();
    const user = userEvent.setup();
    const { container } = render(<Button label={text("fx.check")} variant="primary" onPress={onPress} />, { wrapper: Screen });
    const button = screen.getByRole("button", { name: "Fixture nakijken" });
    expect(button.querySelector("[lang]")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(button).toHaveAttribute("type", "button");
    expect(button).toHaveClass("button", "button--primary");
    const mark = screen.getByRole("button", { name: "EN, English for: Fixture nakijken" });
    expect(button.contains(mark)).toBe(false);
    await user.click(button);
    expect(onPress).toHaveBeenCalledOnce();
    await expectNoAxeViolations(container);
  });

  it("shows its English in place of the label while its mark is pressed, and keeps the press of the button apart", async () => {
    const onPress = vi.fn();
    const user = userEvent.setup();
    render(<Button label={text("fx.check")} variant="outline" onPress={onPress} />, { wrapper: Screen });
    await user.click(screen.getByRole("button", { name: /^EN/ }));
    expect(screen.getByRole("button", { name: "Check" }).querySelector("[lang]")).toHaveAttribute("lang", "en");
    expect(onPress).not.toHaveBeenCalled();
  });

  it("is in English with a disabled, pressed mark while the header switch is on", () => {
    render(
      <Screen showAllEnglish>
        <Button label={text("fx.check")} variant="secondary" />
      </Screen>,
    );
    expect(screen.getByRole("button", { name: "Check" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^EN/ })).toBeDisabled();
  });

  it("has a faded mark out of the Tab order for a label met on every screen, and no mark with the content_only setting", () => {
    const { unmount } = render(<Button label={text("fx.check", "faded")} variant="quiet" />, { wrapper: Screen });
    expect(screen.getByRole("button", { name: /^EN/ })).toHaveAttribute("tabindex", "-1");
    unmount();
    render(
      <Screen enMarkSetting="content_only">
        <Button label={text("fx.check")} variant="quiet" />
      </Screen>,
    );
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });

  it("submits a form with type submit, cannot be pressed when disabled, and hides its icon from screen readers", async () => {
    const onPress = vi.fn();
    const user = userEvent.setup();
    render(<Button label={text("fx.check")} variant="primary" type="submit" isDisabled onPress={onPress} icon={<span>+</span>} />, { wrapper: Screen });
    const button = screen.getByRole("button", { name: "Fixture nakijken" });
    expect(button).toHaveAttribute("type", "submit");
    expect(button.querySelector(".button__icon")).toHaveAttribute("aria-hidden", "true");
    await user.click(button);
    expect(onPress).not.toHaveBeenCalled();
  });
});

describe("Link", () => {
  it("is a link to a path in the app, with its EN mark beside it", async () => {
    const { container } = render(<Link label={text("fx.source")} to="/units/fx-1" />, { wrapper: Screen });
    const link = screen.getByRole("link", { name: "Fixture bron" });
    expect(link).toHaveAttribute("href", "/units/fx-1");
    expect(link).not.toHaveAttribute("target");
    expect(screen.getByRole("button", { name: "EN, English for: Fixture bron" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("opens an address outside the app in a new tab, says so to screen readers, and sends no referrer", async () => {
    const { container } = render(<Link label={text("fx.source")} to="https://example.org/fx" isExternal />, { wrapper: Screen });
    const link = screen.getByRole("link", { name: "Fixture bron (opens in a new tab)" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    await expectNoAxeViolations(container);
  });
});
