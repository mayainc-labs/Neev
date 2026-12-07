import { describe, expect, it } from "vitest";

import { formatDate, formatMoney, formatQty } from "./format";

describe("format", () => {
  it("uses Indian digit groups for money", () => {
    expect(formatMoney("12345678.5")).toBe("₹1,23,45,678.50");
  });
  it("uses Indian digit groups for quantity", () => {
    expect(formatQty("1250000")).toBe("12,50,000");
  });
  it("formats dates as DD-MM-YYYY", () => {
    expect(formatDate("2026-12-08")).toBe("08-12-2026");
  });
});
