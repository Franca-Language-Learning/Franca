// The retrieval card (story E15-007): the learner recalls the word from the cue and types it, and the word is shown
// with its recording after the check. The values are kept in the test, as the lesson player keeps them in the app.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { EnMarkSetting, HelpLadderProps, RetrievalCardProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { EnglishLayerProvider } from "../en-marks";
import { MessagesProvider } from "../messages";
import { RetrievalCard } from "./index";

const NO_HELP: HelpLadderProps = { rung: 0, available: [], onOpen: () => {} };
const RECALL_CUE = { tl: null, en: "Fixture gloss" };
const RECOGNISE_CUE = { tl: "fixturewoord", en: null };
const PICTURE = { url: "/api/v1/media/abc?expires=1&signature=fixture", mime: "image/webp", alt: { tl: null, en: "Fixture picture description" } };
const AUDIO = { url: "/api/v1/media/def?expires=1&signature=fixture", mime: "audio/ogg" };

/** The card inside a catalogue for the fixture language, which has no course-language messages. */
function InFixtureLanguage({ children, showAllEnglish = false, enMarkSetting = "everywhere" }: { children: ReactNode; showAllEnglish?: boolean; enMarkSetting?: EnMarkSetting }) {
  return (
    <MessagesProvider catalogue={{ lang: FIXTURE_LANG, courseLanguage: {}, english: {} }}>
      <EnglishLayerProvider enMarkSetting={enMarkSetting} showAllEnglish={showAllEnglish} onShowAllEnglishChange={() => {}}>
        {children}
      </EnglishLayerProvider>
    </MessagesProvider>
  );
}

function Card(props: Partial<RetrievalCardProps> & { showAllEnglish?: boolean; enMarkSetting?: EnMarkSetting }) {
  const { showAllEnglish, enMarkSetting, ...cardProps } = props;
  const [value, setValue] = useState(props.value ?? "");
  return (
    <InFixtureLanguage showAllEnglish={showAllEnglish ?? false} enMarkSetting={enMarkSetting ?? "everywhere"}>
      <RetrievalCard
        direction="recall"
        cue={RECALL_CUE}
        lang={FIXTURE_LANG}
        onCheck={() => {}}
        verdict={null}
        ladder={NO_HELP}
        {...cardProps}
        value={value}
        onChange={(changed) => {
          props.onChange?.(changed);
          setValue(changed);
        }}
      />
    </InFixtureLanguage>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("RetrievalCard", () => {
  it("shows the English cue of a recall card, and a field for the word in the course language, described by the cue", async () => {
    const { container } = render(<Card />);
    expect(screen.getByText("Fixture gloss")).toHaveAttribute("lang", "en");
    const field = screen.getByRole("textbox", { name: "The word" });
    expect(field).toHaveAttribute("lang", FIXTURE_LANG);
    expect(field).toHaveAttribute("spellcheck", "false");
    expect(field).toHaveAttribute("autocapitalize", "off");
    expect(field).toHaveAccessibleDescription("Fixture gloss");
    await expectNoAxeViolations(container);
  });

  it("shows the word as the cue of a recognition card, and a field for its meaning in English", async () => {
    const { container } = render(<Card direction="recognise" cue={RECOGNISE_CUE} />);
    expect(screen.getByText("fixturewoord")).toHaveAttribute("lang", FIXTURE_LANG);
    const field = screen.getByRole("textbox", { name: "The meaning in English" });
    expect(field).toHaveAttribute("lang", "en");
    expect(field).toHaveAccessibleDescription("fixturewoord");
    await expectNoAxeViolations(container);
  });

  it("shows the picture with its English description when the description has no course-language text", async () => {
    const { container } = render(<Card picture={PICTURE} />);
    const picture = screen.getByRole("img", { name: "Fixture picture description" });
    expect(picture).toHaveAttribute("src", PICTURE.url);
    expect(picture).toHaveAttribute("lang", "en");
    expect(screen.queryByRole("button", { name: /^EN, English for/ })).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("describes the picture in the course language when the description has no English, also while the header switch is on", async () => {
    const picture = { ...PICTURE, alt: { tl: "Fixture beschrijving", en: null } };
    const { container, unmount } = render(<Card direction="recognise" cue={RECOGNISE_CUE} picture={picture} />);
    expect(screen.getByRole("img", { name: "Fixture beschrijving" })).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.queryByRole("button", { name: /^EN, English for/ })).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
    unmount();
    render(<Card direction="recognise" cue={RECOGNISE_CUE} picture={picture} showAllEnglish />);
    expect(screen.getByRole("img", { name: "Fixture beschrijving" })).toHaveAttribute("lang", FIXTURE_LANG);
  });

  it("describes the picture in the course language when the description has both, with an EN mark that shows the English under the picture", async () => {
    const user = userEvent.setup();
    const picture = { ...PICTURE, alt: { tl: "Fixture beschrijving", en: "Fixture picture description" } };
    const { container } = render(<Card direction="recognise" cue={RECOGNISE_CUE} picture={picture} />);
    const image = screen.getByRole("img", { name: "Fixture beschrijving" });
    expect(image).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.queryByText("Fixture picture description")).not.toBeInTheDocument();
    await expectNoAxeViolations(container);

    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture beschrijving" }));
    expect(screen.getByText("Fixture picture description")).toHaveAttribute("lang", "en");
    expect(image).toHaveAccessibleName("Fixture beschrijving");
    expect(image).toHaveAttribute("lang", FIXTURE_LANG);
    await expectNoAxeViolations(container);
  });

  it("shows the English description under the picture while the header switch is on, and keeps the course-language alt text", async () => {
    const picture = { ...PICTURE, alt: { tl: "Fixture beschrijving", en: "Fixture picture description" } };
    const { container } = render(<Card direction="recognise" cue={RECOGNISE_CUE} picture={picture} showAllEnglish />);
    expect(screen.getByRole("img", { name: "Fixture beschrijving" })).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("Fixture picture description")).toHaveAttribute("lang", "en");
    await expectNoAxeViolations(container);
  });

  it("has no EN mark on the picture when the learner's setting is nowhere, and shows the English while the header switch is on", () => {
    const picture = { ...PICTURE, alt: { tl: "Fixture beschrijving", en: "Fixture picture description" } };
    const { unmount } = render(<Card direction="recognise" cue={RECOGNISE_CUE} picture={picture} enMarkSetting="nowhere" />);
    expect(screen.queryByRole("button", { name: /^EN, English for/ })).not.toBeInTheDocument();
    expect(screen.queryByText("Fixture picture description")).not.toBeInTheDocument();
    unmount();
    render(<Card direction="recognise" cue={RECOGNISE_CUE} picture={picture} enMarkSetting="nowhere" showAllEnglish />);
    expect(screen.getByText("Fixture picture description")).toHaveAttribute("lang", "en");
  });

  it("gives a picture with no description an empty alt text and no lang", async () => {
    const { container } = render(<Card picture={{ ...PICTURE, alt: { tl: null, en: null } }} />);
    const picture = container.querySelector("img");
    expect(picture).toHaveAttribute("alt", "");
    expect(picture).not.toHaveAttribute("lang");
    await expectNoAxeViolations(container);
  });

  it("checks the answer when the learner presses Enter in the field, or the Check button", async () => {
    const user = userEvent.setup();
    const onCheck = vi.fn();
    render(<Card onCheck={onCheck} />);
    await user.type(screen.getByRole("textbox", { name: "The word" }), "fixture{Enter}");
    expect(onCheck).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(onCheck).toHaveBeenCalledTimes(2);
  });

  it("does not send an empty answer: focus goes back to the field, with a note", async () => {
    const user = userEvent.setup();
    const onCheck = vi.fn();
    render(<Card onCheck={onCheck} />);
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(onCheck).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: "The word" })).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent("Type your answer, then check it.");
  });

  it("shows and announces a wrong answer, and leaves the field open for another try", async () => {
    const { container } = render(<Card value="fixture" verdict="wrong" />);
    expect(screen.getByText("Not right yet", { selector: ".verdict span" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Not right yet.");
    expect(screen.getByRole("textbox", { name: "The word" })).not.toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "Check" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("reveals the word after the check, announces it with the verdict, and closes the field", async () => {
    const { container } = render(<Card value="fixture answr" verdict="almost" answer={{ text: "fixture answer" }} />);
    expect(screen.getByText("Right, with a small spelling mistake", { selector: ".verdict span" })).toBeInTheDocument();
    const word = screen.getByText("fixture answer", { selector: "dd span" });
    expect(word).toHaveAttribute("lang", FIXTURE_LANG);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Right, with a small spelling mistake. The word: fixture answer");
    expect(status.querySelector(`[lang="${FIXTURE_LANG}"]`)).toHaveTextContent("fixture answer");
    expect(screen.getByRole("textbox", { name: "The word" })).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Check" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Listen to the word" })).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("reveals the English meaning of a recognition card in English", () => {
    render(<Card direction="recognise" cue={RECOGNISE_CUE} value="fixture" verdict="correct" answer={{ text: "fixture meaning" }} />);
    expect(screen.getByText("fixture meaning", { selector: "dd span" })).toHaveAttribute("lang", "en");
    expect(screen.getByRole("status")).toHaveTextContent("Right. The meaning in English: fixture meaning");
  });

  it("plays the recording of the word when the learner presses Listen", async () => {
    const user = userEvent.setup();
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    const { container } = render(<Card value="fixture answer" verdict="correct" answer={{ text: "fixture answer", audio: AUDIO }} />);
    const audio = container.querySelector("audio");
    expect(audio).toHaveAttribute("src", AUDIO.url);
    expect(audio).toHaveAttribute("preload", "none");
    await user.click(screen.getByRole("button", { name: "Listen to the word" }));
    expect(play).toHaveBeenCalledTimes(1);
    await expectNoAxeViolations(container);
  });

  it("moves focus to the revealed word when the button that sent the answer is gone", async () => {
    const user = userEvent.setup();
    function Checked() {
      const [answer, setAnswer] = useState<RetrievalCardProps["answer"]>();
      return <Card value="fixture answer" verdict={answer ? "correct" : null} onCheck={() => setAnswer({ text: "fixture answer" })} {...(answer && { answer })} />;
    }
    render(<Checked />);
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(screen.getByRole("group", { name: "The word" })).toHaveFocus();
  });

  it("keeps focus in the field when the answer was sent with Enter", async () => {
    const user = userEvent.setup();
    function Checked() {
      const [answer, setAnswer] = useState<RetrievalCardProps["answer"]>();
      return <Card verdict={answer ? "correct" : null} onCheck={() => setAnswer({ text: "fixture answer" })} {...(answer && { answer })} />;
    }
    render(<Checked />);
    const field = screen.getByRole("textbox", { name: "The word" });
    await user.type(field, "fixture answer{Enter}");
    expect(field).toHaveFocus();
  });

  it("shows the help ladder under the card", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<Card ladder={{ rung: 0, available: [1, 3], onOpen }} />);
    await user.click(screen.getByRole("button", { name: "Hint" }));
    expect(onOpen).toHaveBeenCalledWith(1);
  });
});
