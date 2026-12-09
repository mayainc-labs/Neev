import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getActiveOrg } from "@/lib/active-org";

import type { Welcome } from "./use-welcome";
import { WelcomeScreen } from "./welcome-screen";

const state: { data: Welcome | undefined } = { data: undefined };
const accept = vi.fn();
const assign = vi.fn();

vi.mock("./use-welcome", () => ({
  useWelcome: () => ({ data: state.data, isPending: false, isError: false }),
  useWelcomeActions: () => ({ accept: { mutate: accept, isPending: false }, register: { mutate: vi.fn() } }),
  useRoles: () => ({ data: [] }),
  useTeamInvitations: () => ({
    list: { data: [] },
    invite: { mutate: vi.fn() },
    revoke: { mutate: vi.fn() },
  }),
}));

const base: Welcome = {
  email: "pankaj@bricksprime.test",
  full_name: "Pankaj Nehra",
  organizations: [],
  invitations: [],
  can_register: false,
  is_platform_admin: false,
};

beforeEach(() => {
  window.localStorage.clear();
  accept.mockReset();
  assign.mockReset();
  vi.stubGlobal("location", { ...window.location, assign });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("WelcomeScreen", () => {
  it("tells a person without an invitation to ask for one", () => {
    state.data = base;
    render(<WelcomeScreen />);
    expect(screen.getByText("You have no access yet")).toBeTruthy();
    expect(screen.queryByText("Register your business")).toBeNull();
  });

  it("lets an invited director start the registration", () => {
    state.data = { ...base, can_register: true };
    render(<WelcomeScreen />);
    fireEvent.click(screen.getByRole("button", { name: /Start/ }));
    expect(screen.getByRole("heading", { name: "Register your business" })).toBeTruthy();
    expect(screen.getByText("Step 1 of 2")).toBeTruthy();
  });

  it("accepts an invitation and opens that business", () => {
    state.data = {
      ...base,
      invitations: [
        {
          id: 7,
          kind: "join",
          organization_name: "BricksPrime Khushi",
          roles: ["accountant"],
          invited_by: "Pankaj",
          expires_at: "2026-12-23T00:00:00Z",
        },
      ],
    };
    accept.mockImplementation((_id, opts) => opts.onSuccess({ id: 5 }));
    render(<WelcomeScreen />);
    expect(screen.getByText("Join BricksPrime Khushi")).toBeTruthy();
    expect(screen.getByText(/As Accountant/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(accept).toHaveBeenCalledWith(7, expect.anything());
    expect(getActiveOrg()).toBe("5");
    expect(assign).toHaveBeenCalledWith("/dashboard");
  });

  it("shows the businesses and the platform screen for a super admin", () => {
    state.data = {
      ...base,
      is_platform_admin: true,
      organizations: [{ id: 2, name: "Shree Sand", trades: [], plan: "business" }],
    };
    render(<WelcomeScreen />);
    fireEvent.click(screen.getByRole("button", { name: /Shree Sand/ }));
    expect(getActiveOrg()).toBe("2");
    expect(screen.getByRole("link", { name: /Platform administration/ }).getAttribute("href")).toBe("/admin");
  });
});
