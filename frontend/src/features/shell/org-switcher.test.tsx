import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getActiveOrg } from "@/lib/active-org";

import { OrgSwitcher } from "./org-switcher";

type Org = { id: number; name: string; trades: string[]; plan: string };
const state: { data: Org[] | undefined } = { data: undefined };

vi.mock("@tanstack/react-query", () => ({ useQuery: () => ({ data: state.data }) }));
vi.mock("@/lib/api/client", () => ({ useApi: () => ({}), apiError: (e: unknown) => e }));
vi.mock("@/features/welcome/dev-user-picker", () => ({ DevUserPicker: () => null }));

const org = (id: number, name: string): Org => ({ id, name, trades: [], plan: "business" });
const assign = vi.fn();
const reload = vi.fn();

beforeEach(() => {
  window.localStorage.clear();
  assign.mockReset();
  reload.mockReset();
  vi.stubGlobal("location", { ...window.location, assign, reload });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("OrgSwitcher", () => {
  it("shows only the name when the user has one organisation", () => {
    state.data = [org(1, "Neev Khushi")];
    render(<OrgSwitcher />);
    expect(screen.getByText("Neev Khushi")).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(assign).not.toHaveBeenCalled();
  });

  it("lets a member of two organisations choose, and keeps the stored choice", () => {
    window.localStorage.setItem("neev.org", "2");
    state.data = [org(1, "Neev Khushi"), org(2, "Second Business")];
    render(<OrgSwitcher />);
    expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("2");
    expect(assign).not.toHaveBeenCalled();
  });

  it("chooses the first organisation when a member of two has no choice yet", () => {
    state.data = [org(1, "Neev Khushi"), org(2, "Second Business")];
    render(<OrgSwitcher />);
    expect(getActiveOrg()).toBe("1");
    expect(assign).toHaveBeenCalledWith("/dashboard");
  });

  it("removes a stored organisation that the user can no longer open", () => {
    window.localStorage.setItem("neev.org", "9");
    state.data = [org(1, "Neev Khushi")];
    render(<OrgSwitcher />);
    expect(getActiveOrg()).toBeNull();
    expect(reload).toHaveBeenCalled();
  });
});
