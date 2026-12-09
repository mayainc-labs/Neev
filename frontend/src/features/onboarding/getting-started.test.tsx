import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GettingStarted } from "./getting-started";
import type { Onboarding } from "./use-onboarding";

const state: { data: Onboarding | undefined } = { data: undefined };
const markSeen = vi.fn();
const forget = vi.fn();

vi.mock("./use-onboarding", () => ({
  useOnboarding: () => ({ data: state.data }),
  useGuideMutations: () => ({
    markSeen: { mutate: markSeen, isPending: false },
    forget: { mutate: forget, isPending: false },
  }),
}));

const steps = (done: boolean[]) =>
  ["company", "financial_year", "yards"].map((key, i) => ({ key, order: i + 1, done: done[i] }));

beforeEach(() => {
  markSeen.mockReset();
  forget.mockReset();
});
afterEach(cleanup);

describe("GettingStarted", () => {
  it("shows the progress and marks the first open step as next", () => {
    state.data = { steps: steps([true, false, false]), hidden: false };
    render(<GettingStarted />);
    expect(screen.getByText("1 of 3 done")).toBeTruthy();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("1");
    const next = screen.getByText("Open the financial year").closest("a");
    expect(next?.textContent).toContain("Start");
    expect(next?.getAttribute("href")).toBe("/settings");
    expect(screen.getByText(/Enter the company/).textContent).toContain("(done)");
  });

  it("hides the checklist for this user", () => {
    state.data = { steps: steps([false, false, false]), hidden: false };
    render(<GettingStarted />);
    fireEvent.click(screen.getByRole("button", { name: "Hide for now" }));
    expect(markSeen).toHaveBeenCalledWith("checklist.hidden");
  });

  it("shows only a link to open it again when it is hidden", () => {
    state.data = { steps: steps([true, false, false]), hidden: true };
    render(<GettingStarted />);
    expect(screen.queryByText("Getting started")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Show the setup checklist \(1 of 3 done\)/ }));
    expect(forget).toHaveBeenCalledWith("checklist.hidden");
  });

  it("shows nothing when every step is done or the user has no step", () => {
    state.data = { steps: steps([true, true, true]), hidden: false };
    const { container, rerender } = render(<GettingStarted />);
    expect(container.innerHTML).toBe("");
    state.data = { steps: [], hidden: false };
    rerender(<GettingStarted />);
    expect(container.innerHTML).toBe("");
  });
});
