import { readFileSync } from "node:fs";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { MessageKey } from "../../../../contracts/ui/components";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";
import { MessagesProvider } from "../messages";
import { Cluster, Grid, gridColumnStep, Panel, Stack } from "./index";

describe("Stack, Cluster and Grid", () => {
  it("are laid out by the style sheet from data attributes, with no style attribute", async () => {
    const { container } = render(
      <Stack gap="m">
        <Cluster gap="xs" align="baseline" justify="space-between">
          <span>Fixture one</span>
        </Cluster>
        <Grid gap="s" minColumn="12.5rem">
          <span>Fixture two</span>
        </Grid>
      </Stack>,
    );
    const stack = container.querySelector(".stack");
    expect(stack).toHaveAttribute("data-gap", "m");
    expect(container.querySelector(".cluster")).toHaveAttribute("data-align", "baseline");
    expect(container.querySelector(".cluster")).toHaveAttribute("data-justify", "space-between");
    expect(container.querySelector(".grid")).toHaveAttribute("data-min-column", "13");
    expect(container.querySelector("[style]")).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("rounds the minimum column width up to a whole rem, so that a column is not narrower than asked", () => {
    expect(gridColumnStep("12rem")).toBe(12);
    expect(gridColumnStep("12.1rem")).toBe(13);
    expect(gridColumnStep("0.5rem")).toBe(1);
    expect(gridColumnStep("90rem")).toBe(40);
  });

  it("has a rule in the style sheet for each column step and each space", () => {
    const layoutCss = readFileSync(`${import.meta.dirname}/layout.css`, "utf-8");
    for (let step = 1; step <= 40; step += 1) expect(layoutCss).toContain(`[data-min-column="${step}"]`);
    for (const space of ["3xs", "2xs", "xs", "s", "m", "l", "xl", "2xl"]) expect(layoutCss).toContain(`[data-gap="${space}"] {`);
  });
});

describe("Panel", () => {
  it("is a region named by its heading when it has a label, with the heading's EN mark", async () => {
    const { container } = render(
      <MessagesProvider catalogue={{ lang: FIXTURE_LANG, courseLanguage: { "fx.turn": "Fixture jouw beurt" }, english: { "fx.turn": "Your turn" } }}>
        <Panel surface="your-turn" label={{ messageKey: "fx.turn" as MessageKey }}>
          <p>Fixture content</p>
        </Panel>
      </MessagesProvider>,
    );
    const region = screen.getByRole("region", { name: "Fixture jouw beurt" });
    expect(region).toHaveClass("panel", "panel--your-turn");
    expect(screen.getByRole("heading", { level: 2, name: "Fixture jouw beurt" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "EN, English for: Fixture jouw beurt" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("is a plain block with the surface when it has no label", () => {
    const { container } = render(
      <Panel surface="rule-wash">
        <p>Fixture content</p>
      </Panel>,
    );
    expect(screen.queryByRole("region")).toBeNull();
    expect(container.firstElementChild).toHaveClass("panel", "panel--rule-wash");
  });
});
