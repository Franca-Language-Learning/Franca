import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { HelpLadderProps, HelpRung, TypedAnswerProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { MessagesProvider } from "../messages";
import { HelpLadder, TypedAnswer } from "./index";

/** The components inside a catalogue for the fixture language, which has no course-language messages. */
function InFixtureLanguage({ children }: { children: ReactNode }) {
  return <MessagesProvider catalogue={{ lang: FIXTURE_LANG, courseLanguage: {}, english: {} }}>{children}</MessagesProvider>;
}

const ONE_GAP: TypedAnswerProps["segments"] = [{ text: "Fixture before " }, { slot: 0 }, { text: " fixture after." }];
const TWO_GAPS: TypedAnswerProps["segments"] = [{ text: "Fixture " }, { slot: 0 }, { text: " and " }, { slot: 1 }, { text: "." }];

/** A typed answer whose values are kept in the test, as the activity keeps them in the app. */
function Answer(props: Partial<TypedAnswerProps> & { onCheck?: () => void }) {
  const [values, setValues] = useState<Record<number, string>>(props.values ?? {});
  return (
    <InFixtureLanguage>
      <TypedAnswer
        segments={ONE_GAP}
        lang={FIXTURE_LANG}
        onCheck={() => {}}
        isChecking={false}
        verdict={null}
        remarks={[]}
        ladders={{}}
        {...props}
        values={values}
        onChange={(slot, value) => {
          props.onChange?.(slot, value);
          setValues((before) => ({ ...before, [slot]: value }));
        }}
      />
    </InFixtureLanguage>
  );
}

describe("TypedAnswer", () => {
  it("has a field in the gap, in the course language, with no spell check, and described by the sentence", async () => {
    const { container } = render(<Answer sentenceEnglish="Fixture sentence in English." />);
    const field = screen.getByRole("textbox", { name: "Your answer" });
    expect(field).toHaveAttribute("lang", FIXTURE_LANG);
    expect(field).toHaveAttribute("spellcheck", "false");
    expect(field).toHaveAttribute("autocapitalize", "off");
    expect(field).toHaveAttribute("autocorrect", "off");
    expect(field).toHaveAccessibleDescription("Fixture before … fixture after.");
    for (const text of screen.getAllByText(/Fixture before/)) expect(text).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByRole("button", { name: "EN, English for: Fixture before … fixture after." })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("names the fields by their number when there are several gaps", () => {
    render(<Answer segments={TWO_GAPS} />);
    expect(screen.getAllByRole("textbox")).toHaveLength(2);
    expect(screen.getByRole("textbox", { name: "Gap 1" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Gap 2" })).toHaveAccessibleDescription("Fixture … and ….");
  });

  it("gives what the learner types to onChange, by gap", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Answer segments={TWO_GAPS} onChange={onChange} />);
    await user.type(screen.getByRole("textbox", { name: "Gap 2" }), "ab");
    expect(onChange).toHaveBeenLastCalledWith(1, "ab");
  });

  it("checks the answer when the learner presses Enter in a gap, or the Check button", async () => {
    const user = userEvent.setup();
    const onCheck = vi.fn();
    render(<Answer onCheck={onCheck} />);
    await user.type(screen.getByRole("textbox", { name: "Your answer" }), "fixture{Enter}");
    expect(onCheck).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(onCheck).toHaveBeenCalledTimes(2);
  });

  it("moves to the first empty gap with Enter, and says that the gaps need an answer, without checking", async () => {
    const user = userEvent.setup();
    const onCheck = vi.fn();
    render(<Answer segments={TWO_GAPS} onCheck={onCheck} />);
    await user.type(screen.getByRole("textbox", { name: "Gap 2" }), "fixture{Enter}");
    expect(onCheck).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: "Gap 1" })).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent("Fill in the gaps, then check your answers.");
  });

  it("does not check a gap that has spaces only", async () => {
    const user = userEvent.setup();
    const onCheck = vi.fn();
    render(<Answer onCheck={onCheck} />);
    await user.type(screen.getByRole("textbox"), "   {Enter}");
    expect(onCheck).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent("Type your answer, then check it.");
  });

  it("does not check again while a check is on its way", async () => {
    const user = userEvent.setup();
    const onCheck = vi.fn();
    render(<Answer onCheck={onCheck} isChecking values={{ 0: "fixture" }} />);
    await user.type(screen.getByRole("textbox"), "{Enter}");
    expect(onCheck).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Check" })).toBeDisabled();
  });

  it("announces a right answer with its verdict word, shows the expected answer, and leaves the gaps read-only", async () => {
    const { container } = render(<Answer verdict="correct" values={{ 0: "fixtures" }} expected={{ 0: "fixture" }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Right");
    expect(screen.getByText("fixture", { selector: "span" })).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText(/Expected answer/)).toBeInTheDocument();
    expect(screen.getByRole("textbox")).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Check" })).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("names the gap of each expected answer when there are several gaps", () => {
    render(<Answer segments={TWO_GAPS} verdict="almost" values={{ 0: "a", 1: "b" }} expected={{ 1: "fixture" }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Right, with a small spelling mistake");
    expect(screen.getByText(/Expected answer for gap 2/)).toBeInTheDocument();
  });

  it("announces a wrong answer with the checker's remarks, as hint strips that underline the part of the answer", async () => {
    const remarks: TypedAnswerProps["remarks"] = [{ slot: 0, message: { en: "Fixture remark." }, span: [2, 5] }];
    const { container } = render(<Answer verdict="wrong" values={{ 0: "a fixture" }} remarks={remarks} />);
    expect(screen.getByRole("status")).toHaveTextContent("Not right yet. Fixture remark.");
    const remark = screen.getByRole("list", { name: "Remarks on your answer" });
    expect(within(remark).getByText("fix")).toHaveClass("typed-answer__span");
    expect(screen.getByRole("textbox")).not.toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "Check" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows a remark in the course language with its EN mark", async () => {
    const user = userEvent.setup();
    render(<Answer verdict="wrong" values={{ 0: "a" }} remarks={[{ slot: 0, message: { en: "Fixture remark.", tl: "Fixture opmerking." } }]} />);
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture opmerking." }));
    expect(screen.getAllByText("Fixture remark.").length).toBeGreaterThan(0);
  });

  it("has the help ladder under the sentence, and a group for each gap when there are several", () => {
    const ladder: HelpLadderProps = { rung: 0, available: [1, 2, 3], onOpen: () => {} };
    const { unmount } = render(<Answer ladders={{ 0: ladder }} />);
    expect(screen.getByRole("button", { name: "Hint" })).toBeInTheDocument();
    expect(screen.queryByRole("group")).not.toBeInTheDocument();
    unmount();
    render(<Answer segments={TWO_GAPS} ladders={{ 0: ladder, 1: ladder }} />);
    expect(within(screen.getByRole("group", { name: "Help for gap 2" })).getByRole("button", { name: "Hint" })).toBeInTheDocument();
  });

  it("comes in the order gap, Check, help with the keyboard", async () => {
    const user = userEvent.setup();
    render(<Answer ladders={{ 0: { rung: 0, available: [1, 2, 3], onOpen: () => {} } }} />);
    await user.tab();
    expect(screen.getByRole("textbox")).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Check" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Hint" })).toHaveFocus();
  });
});

const STEPS: NonNullable<HelpLadderProps["steps"]> = [
  {
    key: "fx:grammar:fixture-rule#one",
    question: { en: "Fixture question one?" },
    outcomes: [
      { no: 1, answer: { en: "Fixture yes" } },
      { no: 2, answer: { en: "Fixture no" } },
    ],
    expectedOutcomeNo: 1,
  },
  {
    key: "fx:grammar:fixture-rule#two",
    question: { en: "Fixture question two?", tl: "Fixture vraag twee?" },
    outcomes: [
      { no: 1, answer: { en: "Fixture this one", tl: "Fixture deze" } },
      { no: 2, answer: { en: "Fixture that one", tl: "Fixture die" } },
    ],
    expectedOutcomeNo: 2,
  },
];

/** A ladder whose open rung and chosen outcomes are kept in the test, as the activity keeps them in the app. */
function Ladder(props: Partial<HelpLadderProps>) {
  const [rung, setRung] = useState<0 | HelpRung>(props.rung ?? 0);
  const [chosen, setChosen] = useState<Record<string, number>>({});
  return (
    <InFixtureLanguage>
      <HelpLadder
        available={[1, 2, 3]}
        hint={{ en: "Fixture hint." }}
        answer={{ text: "fixture", alsoAccepted: ["fixtures"], note: { en: "Fixture note." } }}
        {...props}
        steps={props.steps?.map((step) => ({ ...step, chosenOutcomeNo: chosen[step.key] }))}
        rung={rung}
        onOpen={(next) => {
          props.onOpen?.(next);
          setRung(next);
        }}
        onChooseOutcome={(key, no) => {
          props.onChooseOutcome?.(key, no);
          setChosen((before) => ({ ...before, [key]: no }));
        }}
      />
    </InFixtureLanguage>
  );
}

describe("HelpLadder", () => {
  it("opens the rungs in order, with a button named after the next rung", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    const { container } = render(<Ladder onOpen={onOpen} steps={STEPS} />);
    await user.click(screen.getByRole("button", { name: "Hint" }));
    expect(onOpen).toHaveBeenLastCalledWith(1);
    await user.click(screen.getByRole("button", { name: "Step by step" }));
    expect(onOpen).toHaveBeenLastCalledWith(2);
    await user.click(screen.getByRole("button", { name: "Answer" }));
    expect(onOpen).toHaveBeenLastCalledWith(3);
    expect(screen.getAllByRole("heading", { level: 4 }).map((heading) => heading.textContent)).toEqual(["Hint", "Step by step", "Answer"]);
    expect(screen.queryByRole("button", { name: "Answer" })).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("goes past a rung that the gap does not have", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<Ladder available={[1, 3]} onOpen={onOpen} />);
    await user.click(screen.getByRole("button", { name: "Hint" }));
    await user.click(screen.getByRole("button", { name: "Answer" }));
    expect(onOpen.mock.calls).toEqual([[1], [3]]);
  });

  it("moves focus to the heading of the rung that opens, described by what the rung says", async () => {
    const user = userEvent.setup();
    render(<Ladder steps={STEPS} />);
    await user.click(screen.getByRole("button", { name: "Hint" }));
    const hint = screen.getByRole("heading", { name: "Hint" });
    expect(hint).toHaveFocus();
    expect(hint).toHaveAccessibleDescription("Fixture hint.");
    await user.click(screen.getByRole("button", { name: "Step by step" }));
    expect(screen.getByRole("heading", { name: "Step by step" })).toHaveAccessibleDescription("Step 1 of 2. Fixture question one?");
    await user.click(screen.getByRole("button", { name: "Answer" }));
    expect(screen.getByRole("heading", { name: "Answer" })).toHaveAccessibleDescription(/^fixture/);
  });

  it("does not move focus for a rung that is open when the ladder is first shown", () => {
    render(<Ladder rung={1} />);
    expect(screen.getByRole("heading", { name: "Hint" })).not.toHaveFocus();
  });

  it("asks the steps one at a time, and names a right choice with its verdict word", async () => {
    const user = userEvent.setup();
    const onChooseOutcome = vi.fn();
    render(<Ladder rung={2} steps={STEPS} onChooseOutcome={onChooseOutcome} />);
    const steps = screen.getByRole("list");
    expect(within(steps).getByText("Fixture question one?")).toBeInTheDocument();
    expect(within(steps).queryByText("Fixture vraag twee?")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Fixture yes" }));
    expect(onChooseOutcome).toHaveBeenCalledWith("fx:grammar:fixture-rule#one", 1);
    const result = screen.getByText("Right").closest("[tabindex]");
    expect(result).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Fixture yes" })).not.toBeInTheDocument();
    expect(within(steps).getByText("Fixture vraag twee?")).toHaveAttribute("lang", FIXTURE_LANG);
  });

  it("names a wrong choice at once, with the right one", async () => {
    const user = userEvent.setup();
    const { container } = render(<Ladder rung={2} steps={STEPS} />);
    await user.click(screen.getByRole("button", { name: "Fixture yes" }));
    await user.click(screen.getByRole("button", { name: "Fixture deze" }));
    const result = screen.getByText(/Your choice/).closest("[tabindex]");
    expect(result).toHaveFocus();
    expect(within(result as HTMLElement).getAllByRole("term").map((term) => term.textContent)).toEqual(["Your choice", "The right choice"]);
    const [chosen, right] = within(result as HTMLElement).getAllByRole("definition");
    expect(chosen).toHaveTextContent(/^Fixture deze/);
    expect(right).toHaveTextContent(/^Fixture die/);
    await expectNoAxeViolations(container);
  });

  it("shows the answer in the course language with the other accepted answers and the note", () => {
    render(<Ladder rung={3} />);
    expect(screen.getByText("fixture", { selector: "p > span" })).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText(/Also accepted/)).toBeInTheDocument();
    expect(screen.getByText("fixtures")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("Fixture note.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open the rule card" })).not.toBeInTheDocument();
  });

  it("shows each right option of a choice with several answers on a line of its own", () => {
    // The server gives the right options of such a choice as one answer, with a line break between them.
    render(<Ladder rung={3} answer={{ text: "Fixture right one.\nFixture right two.", alsoAccepted: [] }} />);
    const lines = [screen.getByText("Fixture right one.", { selector: "p > span" }), screen.getByText("Fixture right two.", { selector: "p > span" })];
    for (const line of lines) expect(line).toHaveAttribute("lang", FIXTURE_LANG);
    expect(lines[0]!.nextElementSibling?.tagName).toBe("BR");
    expect(screen.getByRole("heading", { name: "Answer" })).toHaveAccessibleDescription("Fixture right one. Fixture right two.");
  });

  it("opens the rule card from the answer when the screen gives a way to", async () => {
    const user = userEvent.setup();
    const onOpenRuleCard = vi.fn();
    render(<Ladder rung={3} onOpenRuleCard={onOpenRuleCard} />);
    await user.click(screen.getByRole("button", { name: "Open the rule card" }));
    expect(onOpenRuleCard).toHaveBeenCalledTimes(1);
  });

  it("has no button when the open rung is the last one the gap has", () => {
    render(<Ladder rung={1} available={[1]} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
