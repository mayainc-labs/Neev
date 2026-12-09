import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EmailState } from "./email-state";

afterEach(cleanup);

describe("EmailState", () => {
  it("shows a sent email quietly", () => {
    render(<EmailState status="sent" error="" pending={false} onSend={() => {}} />);
    expect(screen.getByText("Email sent")).toBeTruthy();
  });

  it("shows a failed email with the reason, and sends again", () => {
    const onSend = vi.fn();
    render(<EmailState status="failed" error="Address is not verified" pending={false} onSend={onSend} />);
    expect(screen.getByText("Email not sent").getAttribute("title")).toBe("Address is not verified");
    fireEvent.click(screen.getByRole("button", { name: /Send again/ }));
    expect(onSend).toHaveBeenCalledOnce();
  });
});
