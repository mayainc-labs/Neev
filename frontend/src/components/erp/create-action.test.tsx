import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { createActionSlots } from "./create-action";
import { DataTable } from "./data-table";

const action = <button>New party</button>;

afterEach(cleanup);

describe("createActionSlots", () => {
  it("puts the action in the centre when the list has no records", () => {
    expect(createActionSlots({ canCreate: true, noRecords: true, action })).toEqual({
      header: null,
      empty: action,
    });
  });
  it("puts the action in the header when records exist or a filter is active", () => {
    expect(createActionSlots({ canCreate: true, noRecords: false, action })).toEqual({
      header: action,
      empty: null,
    });
  });
  it("gives the hint only when the list has no records, also without the create permission", () => {
    const hint = "A party is a company or a person.";
    expect(createActionSlots({ canCreate: true, noRecords: true, action, hint }).hint).toBe(hint);
    expect(createActionSlots({ canCreate: false, noRecords: true, action, hint }).hint).toBe(hint);
    expect(createActionSlots({ canCreate: true, noRecords: false, action, hint }).hint).toBeUndefined();
  });
  it("gives no action to a user who cannot create", () => {
    expect(createActionSlots({ canCreate: false, noRecords: true, action })).toEqual({
      header: null,
      empty: null,
    });
    expect(createActionSlots({ canCreate: false, noRecords: false, action })).toEqual({
      header: null,
      empty: null,
    });
  });
});

describe("DataTable empty state", () => {
  const props = { caption: "parties", columns: [], rowKey: (r: { id: number }) => r.id };
  it("shows the empty action below the message", () => {
    render(<DataTable {...props} rows={[]} empty="No parties yet." emptyAction={action} />);
    expect(screen.getByText("No parties yet.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "New party" })).toBeTruthy();
  });
  it("shows no action when none is given", () => {
    render(<DataTable {...props} rows={[]} empty="No party matches this search." />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
