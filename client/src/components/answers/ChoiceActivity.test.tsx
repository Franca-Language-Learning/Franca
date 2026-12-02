import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { ChoiceActivityOption, ChoiceActivityProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { type MessageCatalogue, MessagesProvider } from "../messages";
import { ChoiceActivity } from "./ChoiceActivity";

// Interface text in the made-up fixture language, as a pack's interface text would give it.
const CATALOGUE: MessageCatalogue = {
  lang: FIXTURE_LANG,
  courseLanguage: { "element.check": "Fixture controleren" },
  english: {},
};

function Screen({ children, showAllEnglish: initial = false }: { children: ReactNode; showAllEnglish?: boolean }) {
  const [showAllEnglish, setShowAllEnglish] = useState(initial);
  return (
    <MessagesProvider catalogue={CATALOGUE}>
      <EnglishLayerProvider enMarkSetting="everywhere" showAllEnglish={showAllEnglish} onShowAllEnglishChange={setShowAllEnglish}>
        <main>{children}</main>
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}

const OPTIONS: readonly ChoiceActivityOption[] = [
  { no: 0, text: { tl: "Fixture option one.", en: "Fixture option one in English." } },
  { no: 1, text: { tl: "Fixture option two.", en: null } },
  { no: 2, text: { tl: null, en: "Fixture option three, in English only." } },
];

const NO_HELP: ChoiceActivityProps["ladder"] = { rung: 0, available: [3], onOpen: () => {} };

/** The activity with its selection kept in the test, as the lesson page keeps it. */
function Activity(props: Partial<ChoiceActivityProps> & { initial?: number[] }) {
  const { initial = [], onChange, ...rest } = props;
  const [selected, setSelected] = useState<number[]>(initial);
  return (
    <ChoiceActivity
      prompt={{ tl: "Fixture instruction.", en: "Fixture instruction in English." }}
      options={OPTIONS}
      multiple={false}
      lang={FIXTURE_LANG}
      selected={selected}
      onChange={(chosen) => {
        setSelected(chosen);
        onChange?.(chosen);
      }}
      onCheck={() => {}}
      verdict={null}
      ladder={NO_HELP}
      {...rest}
    />
  );
}

const option = (name: string | RegExp) => screen.getByRole("radio", { name });

describe("ChoiceActivity with one answer", () => {
  it("is a radio group named by the instruction, with each option in the course language and its EN mark", async () => {
    render(
      <Screen>
        <Activity />
      </Screen>,
    );
    const group = screen.getByRole("radiogroup", { name: "Fixture instruction." });
    expect(within(group).getAllByRole("radio")).toHaveLength(3);
    expect(screen.getByText("Fixture option one.")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("Fixture option three, in English only.")).toHaveAttribute("lang", "en");
    // The marks are beside the options, outside their labels, and only where the pack has the English.
    expect(screen.getByRole("button", { name: "EN, English for: Fixture option one." })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "EN, English for: Fixture option two." })).not.toBeInTheDocument();
    expect(option("Fixture option one.")).not.toHaveAccessibleName(/EN/);
    await expectNoAxeViolations(document.body);
  });

  it("shows the English of an option in place of it when its EN mark is pressed", async () => {
    const user = userEvent.setup();
    render(
      <Screen>
        <Activity />
      </Screen>,
    );
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture option one." }));
    expect(screen.getByText("Fixture option one in English.")).toHaveAttribute("lang", "en");
    expect(option("Fixture option one in English.")).toBeInTheDocument();
  });

  it("shows the options in English while the header switch is on", () => {
    render(
      <Screen showAllEnglish>
        <Activity />
      </Screen>,
    );
    expect(screen.getByRole("radiogroup", { name: "Fixture instruction in English." })).toBeInTheDocument();
    expect(option("Fixture option one in English.")).toBeInTheDocument();
    // An option with no English stays in the course language.
    expect(option("Fixture option two.")).toBeInTheDocument();
  });

  it("is named by a line of its own when there is no instruction", () => {
    render(
      <Screen>
        <Activity prompt={undefined} />
      </Screen>,
    );
    expect(screen.getByRole("radiogroup", { name: "Answers to choose from" })).toBeInTheDocument();
  });

  it("moves the choice with the arrow keys and checks it with the Check button", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const onCheck = vi.fn();
    render(
      <Screen>
        <Activity onChange={onChange} onCheck={onCheck} />
      </Screen>,
    );
    const check = screen.getByRole("button", { name: "Fixture controleren" });
    expect(check).toBeDisabled();
    // The EN marks on the screen are one Tab stop, and the radio group is the next.
    await user.tab();
    expect(screen.getByRole("button", { name: "EN, English for: Fixture instruction." })).toHaveFocus();
    await user.tab();
    expect(option("Fixture option one.")).toHaveFocus();
    await user.keyboard(" ");
    await user.keyboard("{ArrowDown}");
    expect(option("Fixture option two.")).toBeChecked();
    expect(onChange.mock.calls).toEqual([[[0]], [[1]]]);
    expect(check).toBeEnabled();
    check.focus();
    await user.keyboard("{Enter}");
    expect(onCheck).toHaveBeenCalledTimes(1);
  });
});

describe("ChoiceActivity with several answers", () => {
  it("is a checkbox group that says that several answers can be right", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <Screen>
        <Activity multiple onChange={onChange} />
      </Screen>,
    );
    const group = screen.getByRole("group", { name: "Fixture instruction." });
    expect(group).toHaveAccessibleDescription("Choose all the answers that are right.");
    const boxes = within(group).getAllByRole("checkbox");
    expect(boxes).toHaveLength(3);
    await user.click(screen.getByRole("checkbox", { name: "Fixture option three, in English only." }));
    await user.tab({ shift: true });
    await user.keyboard(" ");
    expect(onChange.mock.calls).toEqual([[[2]], [[1, 2]]]);
    await expectNoAxeViolations(document.body);
  });
});

describe("ChoiceActivity after the check", () => {
  it("announces a wrong answer, and describes the chosen option with the feedback from the server", async () => {
    const options: ChoiceActivityOption[] = [OPTIONS[0]!, { ...OPTIONS[1]!, result: { correct: false, feedback: { en: "Fixture feedback on option two." } } }, OPTIONS[2]!];
    render(
      <Screen>
        <Activity options={options} initial={[1]} verdict="wrong" />
      </Screen>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Not right yet. Change your answer and check it again, or open the help.");
    expect(option("Fixture option two.")).toHaveAccessibleDescription("Not right. Fixture feedback on option two.");
    expect(option("Fixture option one.")).not.toHaveAccessibleDescription();
    // The learner can change the answer and check again.
    expect(screen.getByRole("button", { name: "Fixture controleren" })).toBeEnabled();
    expect(option("Fixture option one.")).not.toHaveAttribute("aria-readonly");
    await expectNoAxeViolations(document.body);
  });

  it("announces a right answer, keeps the answer as it is, and moves focus to the chosen option", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    const options: ChoiceActivityOption[] = [{ ...OPTIONS[0]!, result: { correct: true } }, { ...OPTIONS[1]!, result: { correct: false } }, OPTIONS[2]!];
    const { rerender } = render(
      <Screen>
        <Activity options={OPTIONS} initial={[0]} onChange={onChange} />
      </Screen>,
    );
    screen.getByRole("button", { name: "Fixture controleren" }).focus();
    rerender(
      <Screen>
        <Activity options={options} initial={[0]} verdict="correct" onChange={onChange} />
      </Screen>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Right.");
    expect(option("Fixture option one.")).toHaveFocus();
    expect(option("Fixture option one.")).toHaveAccessibleDescription("Right answer");
    expect(screen.queryByRole("button", { name: "Fixture controleren" })).not.toBeInTheDocument();
    await user.keyboard("{ArrowDown}");
    expect(onChange).not.toHaveBeenCalled();
    await expectNoAxeViolations(document.body);
  });

  it("marks the right answer after a wrong answer that came after the answer rung", () => {
    const options: ChoiceActivityOption[] = [{ ...OPTIONS[0]!, result: { correct: true } }, { ...OPTIONS[1]!, result: { correct: false } }, { ...OPTIONS[2]!, result: { correct: false } }];
    render(
      <Screen>
        <Activity options={options} initial={[1]} verdict="wrong" ladder={{ ...NO_HELP, rung: 3, answer: { text: "Fixture option one.", alsoAccepted: [] } }} />
      </Screen>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Not right. The right answer is marked.");
    expect(option("Fixture option one.")).toHaveAccessibleDescription("Right answer");
    expect(option("Fixture option two.")).toHaveAccessibleDescription("Not right");
    expect(screen.queryByRole("button", { name: "Fixture controleren" })).not.toBeInTheDocument();
  });

  it("has the help ladder under the options", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(
      <Screen>
        <Activity ladder={{ rung: 0, available: [1, 3], onOpen }} />
      </Screen>,
    );
    await user.click(screen.getByRole("button", { name: "Hint" }));
    expect(onOpen).toHaveBeenCalledWith(1);
  });
});
