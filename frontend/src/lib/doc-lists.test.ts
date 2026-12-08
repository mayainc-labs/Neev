import { describe, expect, it } from "vitest";

import { trimZeros } from "./decimal";
import { groupCounts, inGroup, matchesSearch } from "./doc-lists";
import { documentHref } from "./document-links";
import { errorLine } from "./line-errors";
import { ApiError, apiError } from "./api/client";

describe("document lists", () => {
  it("groups statuses", () => {
    expect(inGroup("draft", "open")).toBe(true);
    expect(inGroup("pending", "open")).toBe(true);
    expect(inGroup("approved", "open")).toBe(false);
    expect(inGroup("confirmed", "done")).toBe(true);
    expect(inGroup("cancelled", "done")).toBe(false);
    expect(inGroup("cancelled", "all")).toBe(true);
    expect(groupCounts([{ status: "draft" }, { status: "approved" }, { status: "rejected" }])).toEqual({ open: 1, done: 1, all: 3 });
  });
  it("searches every word", () => {
    expect(matchesSearch("po sunrise", "PO/2026/0001", "Sunrise AAC")).toBe(true);
    expect(matchesSearch("po bhatta", "PO/2026/0001", "Sunrise AAC")).toBe(false);
    expect(matchesSearch("", "x")).toBe(true);
  });
});

describe("decimal and links", () => {
  it("trims zeros only after a point", () => {
    expect(trimZeros("100.0000")).toBe("100");
    expect(trimZeros("7.5000")).toBe("7.5");
    expect(trimZeros("100")).toBe("100");
  });
  it("makes document links", () => {
    expect(documentHref("purchase_order", 12)).toBe("/purchasing/orders?id=12");
    expect(documentHref("claim_write_off", 3)).toBeNull();
  });
});

describe("API errors", () => {
  it("keeps the code and the message", () => {
    const e = apiError({ code: "claim_party_required", message: "Line 2: name the party" });
    expect(e).toBeInstanceOf(ApiError);
    expect(e.code).toBe("claim_party_required");
    expect(errorLine(e)).toEqual({ index: 1, message: "name the party" });
  });
  it("keeps the field of a validation error", () => {
    const e = apiError({ detail: [{ msg: "Input should be greater than 0", loc: ["body", "lines", 0, "quantity"] }] });
    expect(e.field).toBe("lines.0.quantity");
    expect(errorLine(e).index).toBe(0);
    expect(errorLine(e, "charges").index).toBeNull();
  });
});
