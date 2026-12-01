import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { I18nProvider } from "react-aria-components";
import { describe, expect, it, vi } from "vitest";
import type { TextFieldProps } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { Checkbox, RadioGroup, Select, Switch, TextField } from "./index";
import { Screen, text } from "../stories/fixture-screen";

function Field(props: Partial<TextFieldProps>) {
  const [value, setValue] = useState("");
  return <TextField label={text("fx.answer")} value={value} onChange={setValue} purpose="answer" {...props} />;
}

const DEPTHS = [
  { value: "short", label: text("fx.short") },
  { value: "full", label: text("fx.full"), description: text("fx.full_note") },
] as const;

describe("TextField", () => {
  it("is an answer field in the course language, with spell check, autocorrect and autocapitalise off", async () => {
    const user = userEvent.setup();
    const { container } = render(<Field description={text("fx.answer_note")} />, { wrapper: Screen });
    const field = screen.getByRole("textbox", { name: "Fixture antwoord" });
    expect(field).toHaveAttribute("lang", FIXTURE_LANG);
    expect(field).toHaveAttribute("spellcheck", "false");
    expect(field).toHaveAttribute("autocorrect", "off");
    expect(field).toHaveAttribute("autocapitalize", "off");
    expect(field).toHaveAccessibleDescription("Fixture typ het woord.");
    await user.type(field, "fx");
    expect(field).toHaveValue("fx");
    await expectNoAxeViolations(container);
  });

  it("is a form field with the browser's defaults and no lang of its own for purpose form", () => {
    render(<Field purpose="form" />, { wrapper: Screen });
    const field = screen.getByRole("textbox");
    expect(field).not.toHaveAttribute("lang");
    expect(field).not.toHaveAttribute("spellcheck");
  });

  it("has its EN marks beside the label and beside the error message, outside the label", async () => {
    const user = userEvent.setup();
    const { container } = render(<Field errorMessage={text("fx.answer_missing")} isRequired />, { wrapper: Screen });
    const field = screen.getByRole("textbox", { name: "Fixture antwoord" });
    expect(field).toBeRequired();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Fixture typ iets.");
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture antwoord" }));
    expect(screen.getByRole("textbox", { name: "Your answer" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});

describe("RadioGroup", () => {
  function Depth({ onChange = () => {} }: { onChange?: (value: string) => void }) {
    const [value, setValue] = useState<"short" | "full">("full");
    return (
      <RadioGroup
        label={text("fx.depth")}
        options={DEPTHS}
        value={value}
        onChange={(next) => {
          setValue(next);
          onChange(next);
        }}
      />
    );
  }

  it("is a radio group named by its label, with an EN mark beside each option", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    const { container } = render(<Depth onChange={onChange} />, { wrapper: Screen });
    const group = screen.getByRole("radiogroup", { name: "Fixture uitleg" });
    expect(within(group).getByRole("radio", { name: "Fixture lang" })).toBeChecked();
    await user.click(within(group).getByRole("radio", { name: "Fixture kort" }));
    expect(onChange).toHaveBeenCalledWith("short");
    expect(screen.getByRole("button", { name: "EN, English for: Fixture kort" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("describes an option with its description and shows both in English when the option's mark is pressed", async () => {
    const user = userEvent.setup();
    render(<Depth />, { wrapper: Screen });
    expect(screen.getByRole("radio", { name: "Fixture lang" })).toHaveAccessibleDescription("Fixture met voorbeelden");
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture lang" }));
    expect(screen.getByRole("radio", { name: "Full" })).toHaveAccessibleDescription("With examples");
  });

  it("moves the choice with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<Depth />, { wrapper: Screen });
    await user.click(screen.getByRole("radio", { name: "Fixture kort" }));
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("radio", { name: "Fixture lang" })).toBeChecked();
  });
});

describe("Checkbox and Switch", () => {
  it("are a checkbox and a switch named by their labels, with their marks beside them", async () => {
    const onCheckbox = vi.fn();
    const onSwitch = vi.fn();
    const user = userEvent.setup();
    const { container } = render(
      <>
        <Checkbox label={text("fx.audio")} isSelected={false} onChange={onCheckbox} />
        <Switch label={text("fx.words")} isSelected onChange={onSwitch} />
      </>,
      { wrapper: Screen },
    );
    await user.click(screen.getByRole("checkbox", { name: "Fixture geluid" }));
    expect(onCheckbox).toHaveBeenCalledWith(true);
    const toggle = screen.getByRole("switch", { name: "Fixture woorden" });
    expect(toggle).toBeChecked();
    await user.click(toggle);
    expect(onSwitch).toHaveBeenCalledWith(false);
    expect(screen.getAllByRole("button", { name: /^EN, English for/ })).toHaveLength(2);
    await expectNoAxeViolations(container);
  });
});

describe("Select", () => {
  function Choose({ onChange = () => {} }: { onChange?: (value: string) => void }) {
    const [value, setValue] = useState<"short" | "full" | null>(null);
    return (
      <Select
        label={text("fx.depth")}
        options={DEPTHS}
        value={value}
        onChange={(next) => {
          setValue(next);
          onChange(next);
        }}
      />
    );
  }

  it("opens a list of the options in the course language, and gives the chosen value", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    const { container } = render(<Choose onChange={onChange} />, { wrapper: Screen });
    expect(screen.getByRole("button", { name: "EN, English for: Fixture uitleg" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: /^(?!EN,).*Fixture uitleg/ }));
    const list = screen.getByRole("listbox");
    expect(within(list).getByRole("option", { name: "Fixture kort" }).querySelector("[lang]")).toHaveAttribute("lang", FIXTURE_LANG);
    await expectNoAxeViolations(document.body);
    await user.click(within(list).getByRole("option", { name: /Fixture lang/ }));
    expect(onChange).toHaveBeenCalledWith("full");
  });

  it("shows no placeholder text of React Aria's own while nothing is chosen, so the button is named by the label", () => {
    render(
      <I18nProvider locale="de-DE">
        <Screen>
          <Choose />
        </Screen>
      </I18nProvider>,
    );
    expect(document.querySelector(".select__value")).toBeEmptyDOMElement();
    expect(screen.getByRole("button", { name: /^(?!EN,)/ })).toHaveAccessibleName("Fixture uitleg");
  });

  it("shows the options in English while the header switch is on", async () => {
    const user = userEvent.setup();
    render(
      <Screen showAllEnglish>
        <Choose />
      </Screen>,
    );
    await user.click(screen.getByRole("button", { name: /Explanation/ }));
    expect(within(screen.getByRole("listbox")).getByRole("option", { name: "Short" })).toBeInTheDocument();
  });
});
