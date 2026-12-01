import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import type { EnMarkSetting } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider, EnglishSwitch } from "./index";

function Header({ setting = "everywhere", name = { tl: "Fixture alles Engels", en: "English for everything" } }: { setting?: EnMarkSetting; name?: { tl: string | null; en: string } }) {
  const [showAllEnglish, setShowAllEnglish] = useState(false);
  return (
    <EnglishLayerProvider enMarkSetting={setting} showAllEnglish={showAllEnglish} onShowAllEnglishChange={setShowAllEnglish}>
      <header>
        <EnglishSwitch name={name} lang={FIXTURE_LANG} />
      </header>
    </EnglishLayerProvider>
  );
}

describe("EnglishSwitch", () => {
  it("is a switch named in the course language, with a faded EN mark beside it", async () => {
    const { container } = render(<Header />);
    const toggle = screen.getByRole("switch", { name: "Fixture alles Engels" });
    expect(toggle).not.toBeChecked();
    expect(screen.getByText("Fixture alles Engels")).toHaveAttribute("lang", FIXTURE_LANG);
    const mark = screen.getByRole("button", { name: "EN, English for: Fixture alles Engels" });
    expect(mark).toHaveAttribute("tabindex", "-1");
    await expectNoAxeViolations(container);
  });

  it("is turned on and off with the keyboard, and its name is in English while it is on", async () => {
    const user = userEvent.setup();
    const { container } = render(<Header />);

    await user.tab();
    expect(screen.getByRole("switch")).toHaveFocus();
    await user.keyboard(" ");
    expect(screen.getByRole("switch", { name: "English for everything" })).toBeChecked();
    await expectNoAxeViolations(container);
    await user.keyboard(" ");
    expect(screen.getByRole("switch", { name: "Fixture alles Engels" })).not.toBeChecked();
  });

  it("shows its English name when its own mark is pressed, without turning the switch on", async () => {
    const user = userEvent.setup();
    render(<Header />);
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture alles Engels" }));
    expect(screen.getByRole("switch", { name: "English for everything" })).not.toBeChecked();
  });

  it("is named in English, with no mark, when the pack has no name for it", () => {
    render(<Header name={{ tl: null, en: "English for everything" }} />);
    expect(screen.getByRole("switch", { name: "English for everything" })).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("has no mark when the learner's setting is content only or nowhere, because the switch is interface text", () => {
    for (const setting of ["content_only", "nowhere"] as const) {
      const { unmount } = render(<Header setting={setting} />);
      expect(screen.queryByRole("button")).toBeNull();
      unmount();
    }
  });
});
