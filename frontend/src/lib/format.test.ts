import { describe, expect, it } from "vitest";

import {
  compareMoney,
  financialYear,
  formatDate,
  formatDateTime,
  formatMoney,
  formatQty,
  sumMoney,
} from "./format";

describe("format", () => {
  it("uses Indian digit groups for money", () => {
    expect(formatMoney("12345678.5")).toBe("₹1,23,45,678.50");
  });
  it("uses Indian digit groups for quantity", () => {
    expect(formatQty("1250000")).toBe("12,50,000");
  });
  it("formats dates as DD-MM-YYYY", () => {
    expect(formatDate("2026-12-08")).toBe("08-12-2026");
    expect(formatDateTime("2026-12-08T20:00:00Z")).toBe("09-12-2026 01:30");
  });
});

describe("sumMoney", () => {
  it("adds exactly", () => {
    expect(sumMoney(["0.10", "0.20"])).toBe("0.30");
    expect(sumMoney(["184500.00", "48000.00", "6250.50"])).toBe("238750.50");
  });
});

describe("compareMoney", () => {
  it("compares exactly", () => {
    expect(compareMoney("500000.00", "312400.00")).toBe(1);
    expect(compareMoney("6250.00", "6250.00")).toBe(0);
    expect(compareMoney("0.10", "0.20")).toBe(-1);
    expect(compareMoney("-5.00", "1.00")).toBe(-1);
  });
});

describe("financialYear", () => {
  it("starts on 1 April", () => {
    expect(financialYear(new Date(2026, 2, 31))).toBe("2025-26");
    expect(financialYear(new Date(2026, 3, 1))).toBe("2026-27");
    expect(financialYear(new Date(2099, 11, 8))).toBe("2099-00");
  });
});
