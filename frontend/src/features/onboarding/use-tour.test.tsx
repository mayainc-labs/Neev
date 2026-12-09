import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useTour, type TourStep } from "./use-tour";

const markSeen = vi.fn();
const driverMock = vi.fn();

vi.mock("./use-onboarding", () => ({
  useGuides: () => ({ data: new Set<string>(), isPending: false, isError: false }),
  useGuideMutations: () => ({ markSeen: { mutate: markSeen } }),
}));
vi.mock("driver.js", () => ({ driver: (config: unknown) => driverMock(config) }));

const STEPS: TourStep[] = [
  { target: "here", title: "Here", text: "On the screen" },
  { target: "missing", title: "Missing", text: "Not on the screen" },
];

function Screen({ onStart }: { onStart: (start: () => Promise<void>) => void }) {
  const tour = useTour("tour.receipt", STEPS, false);
  onStart(tour.start);
  return <div data-tour="here">Field</div>;
}

afterEach(cleanup);

describe("useTour", () => {
  it("skips a step whose element is missing, and marks the tour seen when it closes", async () => {
    let config: { steps: { element: string }[]; onDestroyed: () => void } | undefined;
    driverMock.mockImplementation((c) => {
      config = c;
      return { drive: vi.fn() };
    });
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    let start: () => Promise<void> = async () => {};
    render(<Screen onStart={(s) => (start = s)} />);
    await act(() => start());
    expect(config?.steps.map((s) => s.element)).toEqual(['[data-tour="here"]']);
    config?.onDestroyed();
    expect(markSeen).toHaveBeenCalledWith("tour.receipt");
    vi.unstubAllGlobals();
  });
});
