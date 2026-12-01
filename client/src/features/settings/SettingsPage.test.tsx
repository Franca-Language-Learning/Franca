import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { AppRoot } from "../../AppRoot";
import type { Invitation, Learner } from "../../api/client";
import { server } from "../../mocks/server";
import { expectNoAxeViolations } from "../../testing/axe";

const OWNER: Learner = {
  uuid: "2f7e4c1a-9b3d-4e5f-8a6b-7c8d9e0f1a2b",
  displayName: "Alex",
  email: "owner@example.org",
  role: "owner",
  status: "active",
  createdAt: "2026-11-12T08:30:00.000Z",
};
const SAM: Learner = {
  uuid: "7c6b5a49-3827-4165-9f0e-d1c2b3a49586",
  displayName: "Sam",
  email: "partner@example.org",
  role: "learner",
  status: "active",
  createdAt: "2026-11-20T19:05:00.000Z",
};
const ROBIN: Learner = { ...SAM, uuid: "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d", displayName: "Robin", email: null, status: "disabled" };
const OPEN: Invitation = { id: 7, email: "friend@example.org", createdAt: "2026-12-01T09:00:00.000Z", expiresAt: "2026-12-15T09:00:00.000Z", status: "open" };
const ACCEPTED: Invitation = { id: 5, email: "partner@example.org", createdAt: "2026-11-20T18:30:00.000Z", expiresAt: "2026-12-04T18:30:00.000Z", status: "accepted" };
const SIGN_IN_AGAIN = () => HttpResponse.json({ detail: "sign-in-again" }, { status: 403 });

/** A mock API with a list of learners and invitations that the changes update, as the server does. */
function ownerApi(learners: Learner[] = [OWNER, SAM, ROBIN], invitations: Invitation[] = [OPEN, ACCEPTED]) {
  const state = { learners: [...learners], invitations: [...invitations], calls: [] as string[] };
  const setStatus = (uuid: string, status: Learner["status"]) => {
    state.learners = state.learners.map((learner) => (learner.uuid === uuid ? { ...learner, status } : learner));
  };
  server.use(
    http.get("*/api/v1/me", () => HttpResponse.json({ displayName: "Alex", role: "owner" })),
    http.get("*/api/v1/learners", () => HttpResponse.json({ learners: state.learners })),
    http.get("*/api/v1/invitations", () => HttpResponse.json({ invitations: state.invitations })),
    http.post("*/api/v1/learners/:uuid/disable", ({ params }) => {
      state.calls.push(`disable ${String(params.uuid)}`);
      setStatus(String(params.uuid), "disabled");
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("*/api/v1/learners/:uuid/enable", ({ params }) => {
      state.calls.push(`enable ${String(params.uuid)}`);
      setStatus(String(params.uuid), "active");
      return new HttpResponse(null, { status: 204 });
    }),
    http.delete("*/api/v1/invitations/:id", ({ params }) => {
      state.calls.push(`withdraw ${String(params.id)}`);
      state.invitations = state.invitations.map((i) => (i.id === Number(params.id) ? { ...i, status: "withdrawn" } : i));
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("*/api/v1/invitations", async ({ request }) => {
      const { email } = (await request.json()) as { email: string };
      state.calls.push(`invite ${email}`);
      const created: Invitation = { id: 9, email, createdAt: "2026-12-01T10:00:00.000Z", expiresAt: "2026-12-15T10:00:00.000Z", status: "open" };
      state.invitations = [created, ...state.invitations];
      return HttpResponse.json(created, { status: 201 });
    }),
  );
  return state;
}

function learnerItem(name: string): HTMLElement {
  return screen.getByRole("heading", { level: 3, name }).closest("li") as HTMLElement;
}

describe("settings page for the owner", () => {
  let api: ReturnType<typeof ownerApi>;
  beforeEach(() => {
    api = ownerApi();
  });

  it("lists the learners with their address and state, and the owner first with no buttons", async () => {
    render(<AppRoot initialPath="/settings" />);
    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    const list = (await screen.findByRole("heading", { level: 3, name: "Alex (you)" })).closest("ul") as HTMLElement;
    expect(within(list).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Alex (you)", "Sam", "Robin"]);
    expect(within(learnerItem("Alex (you)")).queryByRole("button")).toBeNull();
    expect(within(learnerItem("Sam")).getByText("partner@example.org")).toBeInTheDocument();
    expect(within(learnerItem("Sam")).getByText("Joined on 20 Nov 2026.")).toBeInTheDocument();
    expect(within(learnerItem("Robin")).getByText("No Google account")).toBeInTheDocument();
    expect(within(learnerItem("Robin")).getByText("The account is switched off.")).toBeInTheDocument();
    expect(within(learnerItem("Robin")).getByRole("button", { name: "Switch on the account of Robin" })).toBeInTheDocument();
  });

  it("switches off a learner's account after the owner confirms, and moves the focus to the new button", async () => {
    render(<AppRoot initialPath="/settings" />);
    await userEvent.click(await screen.findByRole("button", { name: "Switch off the account of Sam (partner@example.org)" }));
    expect(screen.getByText("Sam will be signed out on all their devices and will not be able to sign in.")).toBeInTheDocument();
    const confirm = screen.getByRole("button", { name: "Switch off Sam’s account" });
    expect(confirm).toHaveFocus();
    await userEvent.click(confirm);

    const switchOn = await screen.findByRole("button", { name: "Switch on the account of Sam (partner@example.org)" });
    expect(switchOn).toHaveFocus();
    expect(within(learnerItem("Sam")).getByText("The account is switched off.")).toBeInTheDocument();
    expect(screen.getByText("Sam’s account is switched off.")).toHaveAttribute("role", "status");
    expect(api.calls).toEqual([`disable ${SAM.uuid}`]);
  });

  it("keeps the account on when the owner cancels, and gives the focus back", async () => {
    render(<AppRoot initialPath="/settings" />);
    await userEvent.click(await screen.findByRole("button", { name: "Switch off the account of Sam (partner@example.org)" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep it on" }));
    expect(screen.getByRole("button", { name: "Switch off the account of Sam (partner@example.org)" })).toHaveFocus();
    expect(api.calls).toEqual([]);
  });

  it("switches on a learner's account", async () => {
    render(<AppRoot initialPath="/settings" />);
    await userEvent.click(await screen.findByRole("button", { name: "Switch on the account of Robin" }));
    expect(await screen.findByRole("button", { name: "Switch off the account of Robin" })).toHaveFocus();
    expect(screen.getByText("Robin’s account is switched on. They need to sign in again on their devices.")).toBeInTheDocument();
    expect(api.calls).toEqual([`enable ${ROBIN.uuid}`]);
  });

  it("lists the invitations and withdraws an open one", async () => {
    render(<AppRoot initialPath="/settings" />);
    const open = (await screen.findByRole("heading", { level: 3, name: "friend@example.org" })).closest("li") as HTMLElement;
    expect(open).toHaveTextContent("Invited on 1 Dec 2026. Open until 15 Dec 2026.");
    const accepted = screen.getByRole("heading", { level: 3, name: "partner@example.org" }).closest("li") as HTMLElement;
    expect(accepted).toHaveTextContent("Accepted.");
    expect(within(accepted).queryByRole("button")).toBeNull();

    await userEvent.click(within(open).getByRole("button", { name: "Withdraw the invitation for friend@example.org" }));

    expect(await screen.findByText("The invitation for friend@example.org is withdrawn.")).toBeInTheDocument();
    expect(open).toHaveTextContent("Withdrawn.");
    expect(within(open).queryByRole("button")).toBeNull();
    expect(screen.getByRole("heading", { level: 2, name: "Invitations" })).toHaveFocus();
    expect(api.calls).toEqual(["withdraw 7"]);
  });

  it("invites someone by the address of their Google account", async () => {
    render(<AppRoot initialPath="/settings" />);
    const address = await screen.findByRole("textbox", { name: "Address of their Google account" });
    expect(address).toHaveAccessibleDescription("For example: name@gmail.com");
    await userEvent.type(address, "  new@example.org {Enter}");

    expect(await screen.findByText("new@example.org is invited. They can sign in with Google until 15 Dec 2026.")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 3, name: "new@example.org" })).toBeInTheDocument();
    expect(address).toHaveValue("");
    expect(api.calls).toEqual(["invite new@example.org"]);
  });

  it("refuses an address that is not an e-mail address before sending it", async () => {
    render(<AppRoot initialPath="/settings" />);
    await userEvent.type(await screen.findByRole("textbox", { name: "Address of their Google account" }), "not an address");
    await userEvent.click(screen.getByRole("button", { name: "Invite" }));
    expect(await screen.findByText("Type the address of the person’s Google account, such as name@gmail.com.")).toBeInTheDocument();
    expect(api.calls).toEqual([]);
  });

  it.each([
    ["switching off", "disable", "switch off an account"],
    ["switching on", "enable", "switch on an account"],
  ] as const)("asks for a new sign-in before %s an account when the last one was more than 15 minutes ago", async (_name, action, words) => {
    server.use(http.post(`*/api/v1/learners/:uuid/${action}`, SIGN_IN_AGAIN));
    render(<AppRoot initialPath="/settings" />);
    if (action === "disable") {
      await userEvent.click(await screen.findByRole("button", { name: /^Switch off the account of Sam/ }));
      await userEvent.click(screen.getByRole("button", { name: "Switch off Sam’s account" }));
    } else {
      await userEvent.click(await screen.findByRole("button", { name: "Switch on the account of Robin" }));
    }
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(`so you need to sign in again before you can ${words}.`);
    expect(alert).toHaveTextContent("then open “Settings” on the home page.");
    expect(within(alert).getByRole("link", { name: "Sign in again" })).toHaveAttribute("href", "/sign-in");
  });

  it("asks for a new sign-in before withdrawing an invitation or inviting someone", async () => {
    server.use(http.delete("*/api/v1/invitations/:id", SIGN_IN_AGAIN), http.post("*/api/v1/invitations", SIGN_IN_AGAIN));
    render(<AppRoot initialPath="/settings" />);
    await userEvent.click(await screen.findByRole("button", { name: "Withdraw the invitation for friend@example.org" }));
    expect(await screen.findByText(/before you can withdraw an invitation\./)).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Address of their Google account" }), "new@example.org{Enter}");
    expect(await screen.findByText(/before you can invite someone\./)).toBeInTheDocument();
  });

  it("explains an invitation that is no longer open and an account that is no longer there", async () => {
    server.use(
      http.delete("*/api/v1/invitations/:id", () => HttpResponse.json({ detail: "There is no open invitation with this id" }, { status: 404 })),
      http.post("*/api/v1/learners/:uuid/enable", () => HttpResponse.json({ detail: "There is no learner with this UUID" }, { status: 404 })),
    );
    render(<AppRoot initialPath="/settings" />);
    await userEvent.click(await screen.findByRole("button", { name: "Withdraw the invitation for friend@example.org" }));
    expect(await screen.findByText("This invitation is no longer open, so there is nothing to withdraw.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Switch on the account of Robin" }));
    expect(await screen.findByText("This learner could not be found. Reload this page to see the current list.")).toBeInTheDocument();
  });

  it("says so when the lists cannot be loaded", async () => {
    server.use(
      http.get("*/api/v1/learners", () => HttpResponse.json({ detail: "" }, { status: 500 })),
      http.get("*/api/v1/invitations", () => HttpResponse.json({ detail: "" }, { status: 500 })),
    );
    render(<AppRoot initialPath="/settings" />);
    expect(await screen.findByText("The learners could not be loaded. Reload this page to try again.")).toBeInTheDocument();
    expect(await screen.findByText("The invitations could not be loaded. Reload this page to try again.")).toBeInTheDocument();
  });

  it("has no invitations to list before the owner invites anyone", async () => {
    ownerApi([OWNER], []);
    render(<AppRoot initialPath="/settings" />);
    expect(await screen.findByText("You have not invited anyone yet.")).toBeInTheDocument();
  });

  it("has no accessibility violations that axe can detect, with a confirmation open", async () => {
    const { container } = render(<AppRoot initialPath="/settings" />);
    await userEvent.click(await screen.findByRole("button", { name: /^Switch off the account of Sam/ }));
    await screen.findByRole("heading", { level: 3, name: "friend@example.org" });
    await expectNoAxeViolations(container);
  });

  it("is reached from the home page", async () => {
    render(<AppRoot initialPath="/" />);
    await userEvent.click(await screen.findByRole("link", { name: "Settings" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
  });
});

describe("settings page for other learners", () => {
  it("has no learners or invitations, and the home page has no link to it", async () => {
    let asked = 0;
    server.use(
      http.get("*/api/v1/me", () => HttpResponse.json({ displayName: "Sam", role: "learner" })),
      http.get("*/api/v1/learners", () => {
        asked += 1;
        return HttpResponse.json({ detail: "Only the owner can do this" }, { status: 403 });
      }),
    );
    const { container, unmount } = render(<AppRoot initialPath="/settings" />);
    expect(await screen.findByText("There are no settings for your account here yet.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Learners" })).toBeNull();
    await expectNoAxeViolations(container);
    unmount();

    render(<AppRoot initialPath="/" />);
    await screen.findByRole("link", { name: "Your devices" });
    expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
    expect(asked).toBe(0);
  });

  it("asks someone who is not signed in to sign in", async () => {
    server.use(http.get("*/api/v1/me", () => HttpResponse.json({ detail: "Not signed in" }, { status: 401 })));
    render(<AppRoot initialPath="/settings" />);
    expect(await screen.findByText(/You are not signed in\./)).toHaveTextContent("then open “Settings” on the home page.");
  });
});
