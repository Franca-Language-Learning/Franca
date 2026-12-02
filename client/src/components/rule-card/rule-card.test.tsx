import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { EnMarkSetting, RuleCardProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { type MessageCatalogue, MessagesProvider } from "../messages";
import { RuleCard } from "./RuleCard";

const CATALOGUE: MessageCatalogue = {
  lang: FIXTURE_LANG,
  courseLanguage: { "element.depth_full": "Fixture full", "rule_card.section.how_it_works": "Fixture how it works" },
  english: {},
};

const PROPS: RuleCardProps = {
  title: { tl: "Fixture rule", en: "Fixture rule in English" },
  depth: "full",
  onDepthChange: () => {},
  sections: [
    { section: "how_it_works", bodyEnHtml: "<p>Fixture body in <strong>English</strong>.</p>", bodyTlHtml: "<p>Fixture body.</p>" },
    { section: "common_errors", bodyEnHtml: "<ul><li>Fixture error.</li></ul><script>window.ran = true</script>" },
  ],
  examples: [
    { text: { tl: "Fixture example.", en: "Fixture example in English." }, worked: true, focus: [8, 15] },
    { text: { tl: "Fixture 𝒳 second.", en: "Fixture second in English." }, worked: false, focus: [10, 16] },
    { text: { tl: "Fixture third." }, worked: false },
  ],
  lang: FIXTURE_LANG,
};

function Screen({ children, enMarkSetting = "everywhere", showAllEnglish = false }: { children: ReactNode; enMarkSetting?: EnMarkSetting; showAllEnglish?: boolean }) {
  return (
    <MessagesProvider catalogue={CATALOGUE}>
      <EnglishLayerProvider enMarkSetting={enMarkSetting} showAllEnglish={showAllEnglish} onShowAllEnglishChange={() => {}}>
        <main>{children}</main>
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}

/** A card whose depth the learner can change, as on a screen. */
function CardWithDepth(props: Partial<RuleCardProps>) {
  const [depth, setDepth] = useState<RuleCardProps["depth"]>(props.depth ?? "full");
  return <RuleCard {...PROPS} {...props} depth={depth} onDepthChange={setDepth} />;
}

const card = () => screen.getByRole("region", { name: /Fixture rule/ });

describe("RuleCard", () => {
  it("is a region on the rule-wash surface named by its title, which has its EN mark", async () => {
    const user = userEvent.setup();
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    expect(card()).toHaveClass("panel", "panel--rule-wash");
    const title = screen.getByRole("heading", { level: 3 });
    expect(title).toHaveTextContent(/^Fixture rule/);
    expect(within(title).getByText("Fixture rule")).toHaveAttribute("lang", FIXTURE_LANG);
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture rule" }));
    expect(title).toHaveTextContent("Fixture rule in English");
    await expectNoAxeViolations(document.body);
  });

  it("has the three depths as a radio group, with the chosen depth checked", () => {
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    const group = screen.getByRole("radiogroup", { name: "Explanation" });
    expect(within(group).getAllByRole("radio").map((radio) => radio.closest("label")?.textContent)).toEqual(["Short", "Fixture full", "Technical"]);
    expect(within(group).getByRole("radio", { name: "Fixture full" })).toBeChecked();
  });

  it("raises onDepthChange when the learner moves the choice with the arrow keys", async () => {
    const user = userEvent.setup();
    const onDepthChange = vi.fn();
    render(
      <Screen>
        <RuleCard {...PROPS} onDepthChange={onDepthChange} />
      </Screen>,
    );
    await user.tab();
    while (document.activeElement?.getAttribute("type") !== "radio") await user.tab();
    expect(screen.getByRole("radio", { name: "Fixture full" })).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(onDepthChange).toHaveBeenLastCalledWith("technical");
    await user.keyboard("{ArrowUp}{ArrowUp}");
    expect(onDepthChange).toHaveBeenLastCalledWith("short");
  });

  it("shows each section under its name, in the order given, with the HTML as elements", () => {
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    const names = screen.getAllByRole("heading", { level: 4 }).map((heading) => heading.textContent);
    expect(names).toEqual(["Fixture how it works", "Common mistakes", "Examples"]);
    expect(screen.getByText("Fixture error.").tagName).toBe("LI");
    expect(document.querySelector("script")).toBeNull();
    expect((window as unknown as { ran?: boolean }).ran).toBeUndefined();
  });

  it("shows a section in the course language with an EN mark that shows its English under it", async () => {
    const user = userEvent.setup();
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    const body = screen.getByText("Fixture body.");
    expect(body.closest("[lang]")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.queryByText(/Fixture body in/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "EN, English for the text of: Fixture how it works" }));
    const english = screen.getByText(/Fixture body in/);
    expect(english.closest("[lang]")).toHaveAttribute("lang", "en");
    expect(within(english).getByText("English").tagName).toBe("STRONG");
    expect(screen.getByText("Fixture body.")).toBeInTheDocument();
  });

  it("shows a section with no course-language text in English, with no EN mark", () => {
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    expect(screen.getByText("Fixture error.").closest("[lang]")).toHaveAttribute("lang", "en");
    expect(screen.queryByRole("button", { name: "EN, English for the text of: Common mistakes" })).not.toBeInTheDocument();
  });

  it("shows the English of every section and example while the header switch is on", () => {
    render(
      <Screen showAllEnglish>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    expect(screen.getByText(/Fixture body in/)).toBeInTheDocument();
    expect(screen.getByText("Fixture example in English.")).toBeInTheDocument();
  });

  it("has no EN marks on the sections and examples when the learner's setting is nowhere, and still shows English with the header switch", () => {
    const { unmount } = render(
      <Screen enMarkSetting="nowhere">
        <RuleCard {...PROPS} />
      </Screen>,
    );
    expect(screen.queryByRole("button", { name: /^EN,/ })).not.toBeInTheDocument();
    unmount();
    render(
      <Screen enMarkSetting="nowhere" showAllEnglish>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    expect(screen.getByText(/Fixture body in/)).toBeInTheDocument();
    expect(screen.getByText("Fixture second in English.")).toBeInTheDocument();
  });

  it("marks the part of each example that the rule is about, counted in code points, and says what the underline means", () => {
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    const marks = Array.from(document.querySelectorAll("mark"));
    expect(marks.map((mark) => mark.textContent)).toEqual(["example", "second"]);
    expect(marks.every((mark) => mark.classList.contains("rule-card__focus"))).toBe(true);
    expect(marks[0]?.closest("[lang]")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("The part of an example that the rule is about is underlined.")).toBeInTheDocument();
  });

  it("marks a worked example as one", () => {
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    const items = within(screen.getByRole("list", { name: "Examples" })).getAllByRole("listitem");
    expect(items.map((item) => within(item).queryByText("Worked example") !== null)).toEqual([true, false, false]);
  });

  it("gives each example with English an EN mark that shows the English under it", async () => {
    const user = userEvent.setup();
    render(
      <Screen>
        <RuleCard {...PROPS} />
      </Screen>,
    );
    expect(screen.queryByText("Fixture example in English.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture example." }));
    expect(screen.getByText("Fixture example in English.")).toHaveAttribute("lang", "en");
    expect(screen.queryByRole("button", { name: "EN, English for: Fixture third." })).not.toBeInTheDocument();
  });

  it.each([
    [[15, 8]],
    [[0, 99]],
    [[3, 3]],
    [[-1, 4]],
    [[1.5, 4]],
    [[2, Number.NaN]],
  ] as const)("shows an example with a focus of %j as plain text, with no mark", (focus) => {
    render(
      <Screen>
        <RuleCard {...PROPS} examples={[{ text: { tl: "Fixture example." }, worked: false, focus: [focus[0], focus[1]] }]} />
      </Screen>,
    );
    expect(document.querySelector("mark")).toBeNull();
    expect(screen.getByText("Fixture example.")).toBeInTheDocument();
    expect(screen.queryByText("The part of an example that the rule is about is underlined.")).not.toBeInTheDocument();
  });

  it("says when there is no explanation at the chosen depth, and has no examples section without examples", () => {
    render(
      <Screen>
        <RuleCard {...PROPS} sections={[]} examples={[]} />
      </Screen>,
    );
    expect(screen.getByText("There is no explanation at this depth. Choose another depth.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Examples" })).not.toBeInTheDocument();
  });

  it("shows the new sections when the depth changes, and keeps focus on the radio group", async () => {
    const user = userEvent.setup();
    const { rerender } = render(
      <Screen>
        <CardWithDepth />
      </Screen>,
    );
    await user.click(screen.getByRole("radio", { name: "Short" }));
    rerender(
      <Screen>
        <CardWithDepth sections={[{ section: "concept", bodyEnHtml: "<p>Fixture short body.</p>" }]} />
      </Screen>,
    );
    expect(screen.getByRole("radio", { name: "Short" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Short" })).toHaveFocus();
    expect(screen.getByText("Fixture short body.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 4, name: "The idea" })).toBeInTheDocument();
  });

  it("names every section of the template", () => {
    const sections = ["concept", "elements", "how_it_works", "variations", "exceptions", "common_errors", "contrast_and_varieties"] as const;
    render(
      <Screen>
        <RuleCard {...PROPS} sections={sections.map((section) => ({ section, bodyEnHtml: `<p>${section}</p>` }))} examples={[]} />
      </Screen>,
    );
    expect(screen.getAllByRole("heading", { level: 4 }).map((heading) => heading.textContent)).toEqual([
      "The idea",
      "The parts",
      "Fixture how it works",
      "Variations",
      "Exceptions",
      "Common mistakes",
      "Contrasts and varieties",
    ]);
  });
});
