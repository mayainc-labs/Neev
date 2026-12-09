import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { type ReactNode } from "react";
import { beforeEach, expect, test, vi } from "vitest";

import { ErpShell } from "@/features/shell/erp-shell";

import { useApprovalQueue } from "./use-approvals";

const mocks = vi.hoisted(() => ({ get: vi.fn() }));

vi.mock("@/lib/api/client", () => ({
  useApi: () => ({ GET: mocks.get }),
  apiError: (error: Error) => error,
}));
vi.mock("@/features/shell/use-me", () => ({
  useMe: () => ({ loaded: true, can: () => true, query: { isError: false } }),
}));
vi.mock("@/features/shell/app-rail", () => ({ AppRail: () => null }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));
vi.mock("@/features/shell/org-switcher", () => ({ useMyOrganizations: () => ({ data: [{ id: 1 }] }) }));

function Probe() {
  const { query } = useApprovalQueue();
  return <span data-testid="approval-status">{query.data?.[0]?.status ?? "missing"}</span>;
}

function provider(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

beforeEach(() => {
  mocks.get.mockReset();
  mocks.get.mockResolvedValue({
    data: [
      {
        id: 7,
        number: "AP-7",
        document_id: 12,
        document_type: "purchase_order",
        document_type_label: "Purchase order",
        party_name: "Sample supplier",
        amount: "1000.00",
        submitted_by_name: "Director",
        waiting_hours: 2,
        status: "pending",
        flag: "",
        summary: {},
      },
    ],
  });
});

test("the approvals page reads mapped rows after the rail refreshes the queue", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  const wrapper = provider(client);
  const view = render(<ErpShell showUser={false} />, { wrapper });
  await waitFor(() => expect(mocks.get).toHaveBeenCalledTimes(1));
  await client.invalidateQueries({ queryKey: ["approvals", "pending"] });
  expect(mocks.get).toHaveBeenCalledTimes(2);
  view.rerender(
    <>
      <ErpShell showUser={false} />
      <Probe />
    </>,
  );
  await waitFor(() => expect(screen.getByTestId("approval-status").textContent).toBe("pending_approval"));
});
