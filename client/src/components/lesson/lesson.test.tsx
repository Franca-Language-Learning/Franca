import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { LessonPlayerProps, LessonStep, MessageKey, StepNavItem } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { type MessageCatalogue, MessagesProvider } from "../messages";
import { LessonPlayer } from "./LessonPlayer";
import { StepNav } from "./StepNav";

// Element names in the made-up fixture language, as a pack's ui.yaml would give them.
const CATALOGUE: MessageCatalogue = {
  lang: FIXTURE_LANG,
  courseLanguage: {
    "element.step_input": "Fixture invoer",
    "element.step_notice": "Fixture opmerken",
    "element.step_practise": "Fixture oefenen",
    "element.continue": "Fixture verder",
    "element.stop": "Fixture stop",
    "lesson.activity_of": "Fixture opdracht {index} van {count}",
  },
  english: {},
};

function Screen({ children }: { children: ReactNode }) {
  const [showAllEnglish, setShowAllEnglish] = useState(false);
  return (
    <MessagesProvider catalogue={CATALOGUE}>
      <EnglishLayerProvider enMarkSetting="everywhere" showAllEnglish={showAllEnglish} onShowAllEnglishChange={setShowAllEnglish}>
        <main>{children}</main>
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}

const item = (step: LessonStep, state: StepNavItem["state"]): StepNavItem => ({
  step,
  state,
  label: { messageKey: `element.step_${step}` as MessageKey, enMark: "faded" },
});

const STEPS: readonly StepNavItem[] = [item("input", "done"), item("notice", "current"), item("practise", "to-do")];

describe("StepNav", () => {
  it("is a list of links in a nav landmark, with the current step marked and the done steps named as done", async () => {
    render(
      <Screen>
        <StepNav steps={STEPS} onSelect={() => {}} />
      </Screen>,
    );
    const nav = screen.getByRole("navigation", { name: "Steps of the lesson" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual(["Fixture invoer (done)", "Fixture opmerken", "Fixture oefenen"]);
    expect(within(nav).getByRole("list").tagName).toBe("OL");
    expect(links[1]).toHaveAttribute("aria-current", "step");
    expect(links[0]).not.toHaveAttribute("aria-current");
    await expectNoAxeViolations(document.body);
  });

  it("opens any step, done or not, with the pointer or with Enter", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <Screen>
        <StepNav steps={STEPS} onSelect={onSelect} />
      </Screen>,
    );
    await user.click(screen.getByRole("link", { name: /Fixture oefenen/ }));
    screen.getByRole("link", { name: /Fixture invoer/ }).focus();
    await user.keyboard("{Enter}");
    expect(onSelect.mock.calls).toEqual([["practise"], ["input"]]);
  });

  it("has a faded EN mark beside each step name, out of the Tab order", async () => {
    const user = userEvent.setup();
    render(
      <Screen>
        <StepNav steps={STEPS} onSelect={() => {}} />
      </Screen>,
    );
    const marks = screen.getAllByRole("button", { name: /^EN, English for: Fixture/ });
    expect(marks).toHaveLength(3);
    for (const mark of marks) expect(mark).toHaveAttribute("tabindex", "-1");
    await user.click(marks[2]!);
    expect(screen.getByRole("link", { name: "Practise" })).toBeInTheDocument();
  });
});

function Player(props: Partial<LessonPlayerProps>) {
  return (
    <Screen>
      <LessonPlayer
        title={{ tl: "Fixture les drie", en: "Fixture lesson three" }}
        steps={STEPS}
        activity={{ index: 2, count: 6 }}
        mode="learn"
        onSelectStep={() => {}}
        onStop={() => {}}
        onContinue={() => {}}
        canContinue
        {...props}
      >
        {props.children ?? <p>Fixture activity</p>}
      </LessonPlayer>
    </Screen>
  );
}

describe("LessonPlayer", () => {
  it("has the lesson title, the steps, the progress and the activity, with the headings in order", async () => {
    render(<Player />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Fixture les drie");
    const step = screen.getByRole("heading", { level: 2 });
    expect(step).toHaveTextContent("Fixture opmerken");
    expect(screen.getByRole("region", { name: "Fixture opmerken" })).toContainElement(screen.getByText("Fixture activity"));
    expect(screen.getByRole("navigation", { name: "Steps of the lesson" })).toBeInTheDocument();
    await expectNoAxeViolations(document.body);
  });

  it("gives the progress as a value and as text, which also describes the step heading", () => {
    render(<Player />);
    const progress = screen.getByRole("progressbar", { name: "Lesson progress" });
    expect(progress).toHaveAttribute("aria-valuenow", "2");
    expect(progress).toHaveAttribute("aria-valuemin", "0");
    expect(progress).toHaveAttribute("aria-valuemax", "6");
    expect(progress).toHaveAttribute("aria-valuetext", "Fixture opdracht 2 van 6");
    expect(screen.getByRole("heading", { level: 2 })).toHaveAccessibleDescription("Fixture opdracht 2 van 6");
  });

  it("goes on with Continue, which is turned off while the activity needs an answer", async () => {
    const user = userEvent.setup();
    const onContinue = vi.fn();
    const { rerender } = render(<Player onContinue={onContinue} canContinue={false} />);
    const button = screen.getByRole("button", { name: "Fixture verder" });
    expect(button).toBeDisabled();
    rerender(<Player onContinue={onContinue} canContinue />);
    await user.click(screen.getByRole("button", { name: "Fixture verder" }));
    expect(onContinue).toHaveBeenCalledTimes(1);
  });

  it("stops with the Stop button, outside the your-turn surface", async () => {
    const user = userEvent.setup();
    const onStop = vi.fn();
    render(<Player onStop={onStop} />);
    const stop = screen.getByRole("button", { name: "Fixture stop" });
    expect(screen.getByRole("region", { name: "Fixture opmerken" })).not.toContainElement(stop);
    await user.click(stop);
    expect(onStop).toHaveBeenCalledTimes(1);
  });

  it("passes a step chosen in the step navigation on", async () => {
    const user = userEvent.setup();
    const onSelectStep = vi.fn();
    render(<Player onSelectStep={onSelectStep} />);
    await user.click(screen.getByRole("link", { name: /Fixture invoer/ }));
    expect(onSelectStep).toHaveBeenCalledWith("input");
  });

  it("moves focus to the step heading when the activity changes, and not when the player is first shown", () => {
    const { rerender } = render(<Player />);
    const heading = screen.getByRole("heading", { level: 2 });
    expect(heading).not.toHaveFocus();
    expect(heading).toHaveAttribute("tabindex", "-1");
    rerender(<Player activity={{ index: 3, count: 6 }} />);
    expect(heading).toHaveFocus();
  });

  it("says when the lesson is a redo or a preview", () => {
    const { rerender } = render(<Player />);
    expect(screen.queryByText(/again|preview/i)).not.toBeInTheDocument();
    rerender(<Player mode="redo" />);
    expect(screen.getByText("You are doing this lesson again.")).toBeInTheDocument();
    rerender(<Player mode="preview" />);
    expect(screen.getByText("This is a preview. Your answers are checked, and no new words are added to your reviews.")).toBeInTheDocument();
  });
});
