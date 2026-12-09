"use client";

import { ApprovalQueue } from "./approval-queue";
import { useApprovalQueue } from "./use-approvals";

const EMPTY: never[] = [];

/** The approval queue on API data. */
export function ApprovalsScreen() {
  const { query, actions } = useApprovalQueue();
  const state = query.isPending ? "loading" : query.isError ? "error" : "ready";
  return (
    <ApprovalQueue
      initial={query.data ?? EMPTY}
      state={state}
      onRetry={() => query.refetch()}
      actions={actions}
    />
  );
}
