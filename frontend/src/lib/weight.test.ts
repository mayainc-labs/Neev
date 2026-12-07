import { describe, expect, it } from "vitest";

import { formatWait, waitBarWidth, weightForAmount } from "./weight";

describe("weightForAmount", () => {
  it("clamps at both ends", () => {
    expect(weightForAmount("3600.00")).toBe(320);
    expect(weightForAmount("500000.00")).toBe(900);
  });
  it("grows with value", () => {
    expect(weightForAmount("312400.00")).toBeGreaterThan(weightForAmount("48000.00") + 200);
  });
  it("is fixed: ₹50,000 is always 610", () => {
    expect(weightForAmount("50000.00")).toBe(610);
  });
});

describe("wait", () => {
  it("is 3 px per hour, capped at 48 h", () => {
    expect(waitBarWidth(6)).toBe(18);
    expect(waitBarWidth(100)).toBe(144);
  });
  it("formats short and long waits", () => {
    expect(formatWait(0.67)).toBe("40 min");
    expect(formatWait(51)).toBe("2 d 3 h");
  });
});
