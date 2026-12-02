import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { HelpLadderProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { type MessageCatalogue, MessagesProvider } from "../messages";
import { HelpLadder } from "./HelpLadder";

// Element names in the made-up fixture language, as a pack's ui.yaml would give them.
const CATALOGUE: MessageCatalogue = {
  lang: FIXTURE_LANG,
  courseLanguage: { "element.hint": "Fixture tip", "element.step_by_step": "Fixture stap voor stap", "element.answer": "Fixture antwoord" },
  english: {},
};

function Screen({ children }: { children: ReactNode }) {
  return (
    <MessagesProvider catalogue={CATALOGUE}>
      <EnglishLayerProvider enMarkSetting="everywhere" showAllEnglish={false} onShowAllEnglishChange={() => {}}>
        <main>{children}</main>
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}

const STEPS: NonNullable<HelpLadderProps["steps"]> = [
  {
    key: "fx:grammar:niet-geen-rule#ng-1",
    question: { en: "Fixture question one?" },
    outcomes: [
      { no: 1, answer: { en: "Fixture outcome yes." } },
      { no: 2, answer: { en: "Fixture outcome no." } },
    ],
    expectedOutcomeNo: 1,
  },
];

describe("HelpLadder", () => {
  it("opens the rungs in order, with a button for the next rung the gap has", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    const { rerender } = render(
      <Screen>
        <HelpLadder rung={0} available={[1, 3]} onOpen={onOpen} />
      </Screen>,
    );
    expect(screen.queryByRole("button", { name: "Fixture antwoord" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Fixture tip" }));
    expect(onOpen).toHaveBeenLastCalledWith(1);
    rerender(
      <Screen>
        <HelpLadder rung={1} available={[1, 3]} onOpen={onOpen} hint={{ en: "Fixture hint." }} />
      </Screen>,
    );
    expect(screen.getByText("Fixture hint.")).toHaveAttribute("lang", "en");
    await user.click(screen.getByRole("button", { name: "Fixture antwoord" }));
    expect(onOpen).toHaveBeenLastCalledWith(3);
    await expectNoAxeViolations(document.body);
  });

  it("moves focus to the heading of a rung when it opens", () => {
    const { rerender } = render(
      <Screen>
        <HelpLadder rung={0} available={[1, 3]} onOpen={() => {}} />
      </Screen>,
    );
    rerender(
      <Screen>
        <HelpLadder rung={1} available={[1, 3]} onOpen={() => {}} hint={{ en: "Fixture hint.", tl: "Fixture tip in de taal." }} />
      </Screen>,
    );
    expect(screen.getByRole("heading", { name: "Fixture tip" })).toHaveFocus();
    // A hint that the pack has in the course language is shown in it, with its EN mark.
    expect(screen.getByText("Fixture tip in de taal.")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByRole("button", { name: "EN, English for: Fixture tip in de taal." })).toBeInTheDocument();
  });

  it("asks the steps of the rule one at a time, and says at once whether the chosen outcome is right", async () => {
    const user = userEvent.setup();
    const onChooseOutcome = vi.fn();
    const ladder = (chosen?: number) => (
      <Screen>
        <HelpLadder rung={2} available={[1, 2, 3]} onOpen={() => {}} steps={[{ ...STEPS[0]!, chosenOutcomeNo: chosen }]} onChooseOutcome={onChooseOutcome} />
      </Screen>
    );
    const { rerender } = render(ladder());
    const group = screen.getByRole("radiogroup", { name: "Fixture question one?" });
    await user.click(within(group).getByRole("radio", { name: "Fixture outcome no." }));
    expect(onChooseOutcome).toHaveBeenLastCalledWith("fx:grammar:niet-geen-rule#ng-1", 2);
    rerender(ladder(2));
    expect(within(group).getByRole("radio", { name: "Fixture outcome no." })).toHaveAccessibleDescription("Not right. Try another answer.");
    await user.click(within(group).getByRole("radio", { name: "Fixture outcome yes." }));
    rerender(ladder(1));
    expect(within(group).getByRole("radio", { name: "Fixture outcome yes." })).toHaveAccessibleDescription("Right.");
    expect(screen.getByRole("button", { name: "Fixture antwoord" })).toBeInTheDocument();
    await expectNoAxeViolations(document.body);
  });

  it("shows the answer in the course language with the other accepted answers, the note and the rule card link", async () => {
    const user = userEvent.setup();
    const onOpenRuleCard = vi.fn();
    render(
      <Screen>
        <HelpLadder
          rung={3}
          available={[1, 3]}
          onOpen={() => {}}
          hint={{ en: "Fixture hint." }}
          answer={{ text: "Fixture answer.", alsoAccepted: ["Fixture other answer."], note: { en: "Fixture note on the answer." } }}
          onOpenRuleCard={onOpenRuleCard}
        />
      </Screen>,
    );
    expect(screen.getByText("Fixture answer.")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("Also accepted:")).toBeInTheDocument();
    expect(screen.getByText("Fixture other answer.")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("Fixture note on the answer.")).toBeInTheDocument();
    // Each rung that is open stays shown, and there is no rung left to open.
    expect(screen.getByText("Fixture hint.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Fixture tip" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Fixture antwoord" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Open the rule card" }));
    expect(onOpenRuleCard).toHaveBeenCalledTimes(1);
    await expectNoAxeViolations(document.body);
  });
});
