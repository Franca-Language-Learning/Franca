import { createMemoryHistory, createRootRoute, createRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { AppRoot, RouteFrame } from "./AppRoot";
import { Link } from "./components/controls";
import { Screen, text } from "./components/stories/fixture-screen";
import { server } from "./mocks/server";

describe("routes", () => {
  it("shows the home page at /", async () => {
    server.use(http.get("*/api/v1/health", () => HttpResponse.json({ status: "ok", version: "0.1.0" })));
    render(<AppRoot initialPath="/" />);
    expect(await screen.findByRole("heading", { level: 1, name: "Franca" })).toBeInTheDocument();
  });

  it("shows a page-not-found message with a link home for an unknown address", async () => {
    render(<AppRoot initialPath="/no-such-page" />);
    expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to the home page" })).toHaveAttribute("href", "/");
  });

  it("opens a path in the app from a Link of the component library without loading the page again", async () => {
    const user = userEvent.setup();
    const root = createRootRoute({ component: RouteFrame });
    const start = createRoute({
      getParentRoute: () => root,
      path: "/",
      component: () => (
        <Screen>
          <Link label={text("fx.source")} to="/fixture-next" />
        </Screen>
      ),
    });
    const next = createRoute({ getParentRoute: () => root, path: "/fixture-next", component: () => <h1>Fixture next page</h1> });
    const router = createRouter({ routeTree: root.addChildren([start, next]), history: createMemoryHistory({ initialEntries: ["/"] }) });
    render(<RouterProvider router={router} />);
    const link = await screen.findByRole("link", { name: "Fixture bron" });
    expect(link).toHaveAttribute("href", "/fixture-next");
    await user.click(link);
    expect(await screen.findByRole("heading", { level: 1, name: "Fixture next page" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/fixture-next");
  });
});
