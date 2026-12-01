import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import type { EnMarkProps, MessageKey, TextKind } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnMark, enMarkLabel } from "./index";
import { englishText } from "./text";

/** A mark on its own, as a typed answer has it beside a sentence with gaps (TypedAnswerProps.sentenceEnglish). */
function MarkBesideGaps({ kind, emphasis }: { kind: TextKind; emphasis?: EnMarkProps["emphasis"] }) {
  const [isPressed, setPressed] = useState(false);
  return (
    <p>
      <span lang={FIXTURE_LANG}>Fixture ___ zin.</span>
      <EnMark
        english="Fixture sentence in English."
        kind={kind}
        isPressed={isPressed}
        onPressedChange={setPressed}
        emphasis={emphasis}
        label={enMarkLabel("Fixture ___ zin.")}
      />
    </p>
  );
}

describe("EnMark", () => {
  it("is a toggle button named by its label, with EN as its visible text", async () => {
    const { container } = render(<MarkBesideGaps kind="sentence" />);
    const mark = screen.getByRole("button", { name: "EN, English for: Fixture ___ zin." });
    expect(mark).toHaveTextContent(/^EN$/);
    expect(mark).toHaveAttribute("aria-pressed", "false");
    await expectNoAxeViolations(container);
  });

  it("shows the English under a sentence after itself while it is pressed", async () => {
    const user = userEvent.setup();
    const { container } = render(<MarkBesideGaps kind="sentence" />);
    await user.click(screen.getByRole("button"));
    expect(screen.getByText("Fixture sentence in English.")).toHaveAttribute("lang", "en");
    await expectNoAxeViolations(container);
  });

  it("does not show a label's English itself, because ContentText puts it in place of the label", async () => {
    const user = userEvent.setup();
    render(<MarkBesideGaps kind="label" />);
    await user.click(screen.getByRole("button"));
    expect(screen.getByRole("button")).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText("Fixture sentence in English.")).toBeNull();
  });

  it("is in the Tab order when it has the normal emphasis and out of it when it is faded", () => {
    const { unmount } = render(<MarkBesideGaps kind="sentence" />);
    expect(screen.getByRole("button")).not.toHaveAttribute("tabindex", "-1");
    unmount();
    render(<MarkBesideGaps kind="sentence" emphasis="faded" />);
    expect(screen.getByRole("button")).toHaveAttribute("tabindex", "-1");
  });

  it("refuses a label key that has no English text, so a missing message is found in the tests", () => {
    expect(() => englishText({ messageKey: "fx.missing" as MessageKey })).toThrow("fx.missing");
  });
});
