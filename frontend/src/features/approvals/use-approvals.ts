"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { ApproveResult, PendingDocument, QueueActions } from "./types";

type ApprovalOut = components["schemas"]["ApprovalOut"];
type Summary = {
  type_note?: string;
  party_note?: string;
  facts?: { label: string; value: string }[];
  lines?: { label: string; amount: string }[];
  unit_cost?: { label: string; value: string };
};

const QUEUE_KEY = ["approvals", "pending"] as const;

/** One API row as the queue shows it. The summary is written by the document module at submit. */
export function toPendingDocument(row: ApprovalOut): PendingDocument {
  const summary = row.summary as Summary;
  return {
    id: String(row.id),
    number: row.number,
    documentId: row.document_id,
    type: row.document_type,
    typeLabel: row.document_type_label,
    typeNote: summary.type_note ?? row.document_type_label,
    party: row.party_name,
    partyNote: summary.party_note ?? "",
    amount: row.amount,
    submittedBy: row.submitted_by_name,
    waitingHours: row.waiting_hours ?? 0,
    status: "pending_approval",
    flag: row.flag || undefined,
    facts: summary.facts ?? [],
    lines: summary.lines ?? [],
    unitCost: summary.unit_cost,
  };
}

/** The pending queue from the API, and the decisions as API calls. */
export function useApprovalQueue() {
  const api = useApi();
  const client = useQueryClient();

  const query = useQuery({
    queryKey: QUEUE_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/approvals", { params: { query: { status: "pending" } } });
      if (error) throw apiError(error);
      return data.map(toPendingDocument);
    },
  });

  const refresh = () => client.invalidateQueries({ queryKey: ["approvals"] });

  const approve = useMutation({
    mutationFn: async ({ ids, overrideReason }: { ids: string[]; overrideReason?: string }): Promise<ApproveResult> => {
      if (ids.length === 1) {
        const { error } = await api.POST("/api/v1/approvals/{request_id}/approve", {
          params: { path: { request_id: Number(ids[0]) } },
          body: { override_reason: overrideReason ?? "" },
        });
        if (error) return { posted: [], failed: [{ id: ids[0], number: ids[0], message: apiError(error).message }] };
        return { posted: ids, failed: [] };
      }
      const { data, error } = await api.POST("/api/v1/approvals/bulk-approve", {
        body: { request_ids: ids.map(Number) },
      });
      if (error) throw apiError(error);
      return {
        posted: data.filter((r) => r.result === "posted").map((r) => String(r.request_id)),
        failed: data
          .filter((r) => r.result === "failed")
          .map((r) => ({ id: String(r.request_id), number: r.number, message: r.message })),
      };
    },
    onSettled: refresh,
  });

  const decide = useMutation({
    mutationFn: async ({ id, decision, reason }: { id: string; decision: "return" | "reject"; reason: string }) => {
      const path = { request_id: Number(id) };
      const { error } =
        decision === "return"
          ? await api.POST("/api/v1/approvals/{request_id}/return", { params: { path }, body: { reason } })
          : await api.POST("/api/v1/approvals/{request_id}/reject", { params: { path }, body: { reason } });
      if (error) throw apiError(error);
    },
    onSettled: refresh,
  });

  const actions: QueueActions = useMemo(
    () => ({
      approve: (ids, overrideReason) => approve.mutateAsync({ ids, overrideReason }),
      decide: (id, decision, reason) => decide.mutateAsync({ id, decision, reason }),
    }),
    [approve, decide],
  );

  return { query, actions };
}
