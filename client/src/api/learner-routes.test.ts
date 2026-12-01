// The routes for the owner's screen for learners in the mock API made from the contract (story E02-008, decision record
// 0008). The screen can be built against these answers before the server has the routes. A route or field that is
// renamed in the contract is a type error here.
import createClient from "openapi-fetch";
import { describe, expect, it } from "vitest";
import type { components, paths } from "./schema";

const api = createClient<paths>({ baseUrl: globalThis.location.origin, fetch: (request) => globalThis.fetch(request) });
const learner = { learnerUuid: "7c6b5a49-3827-4165-9f0e-d1c2b3a49586" };

describe("learner routes in the mock API", () => {
  it("lists the owner first, and a learner with no Google address", async () => {
    const { data } = await api.GET("/api/v1/learners");
    expect(data?.learners[0]).toMatchObject({ role: "owner", status: "active" });
    expect(data?.learners.map((entry) => entry.email)).toContain(null);
  });

  it("disables and enables a learner with no content in the answer", async () => {
    const disabled = await api.POST("/api/v1/learners/{learnerUuid}/disable", { params: { path: learner } });
    const enabled = await api.POST("/api/v1/learners/{learnerUuid}/enable", { params: { path: learner } });
    expect([disabled.response.status, enabled.response.status]).toEqual([204, 204]);
  });

  it("withdraws an invitation by the id that the list gives", async () => {
    const { data } = await api.GET("/api/v1/invitations");
    const open = data?.invitations.find((invitation) => invitation.status === "open");
    expect(open?.id).toEqual(expect.any(Number));
    const { response } = await api.DELETE("/api/v1/invitations/{invitationId}", { params: { path: { invitationId: open?.id ?? 0 } } });
    expect(response.status).toBe(204);
  });

  it("types the invitation status as one of four values", () => {
    const statuses: components["schemas"]["InvitationOut"]["status"][] = ["open", "accepted", "withdrawn", "expired"];
    expect(statuses).toHaveLength(4);
  });
});
