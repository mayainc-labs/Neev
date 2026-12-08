"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type BillSummary = S["BillSummary"];
export type Bill = S["BillOut"];
export type BillIn = S["BillIn"];
export type BillLineIn = S["BillLineIn"];
export type BillLine = S["BillLineOut"];
export type Billable = S["BillableOut"];
export type DocumentKind = BillIn["supplier_document_kind"];

export const DOCUMENT_KIND_LABEL: Record<DocumentKind, string> = {
  gst_invoice: "GST invoice",
  other_commercial_document: "Other commercial document",
};

/** The plain text of each warning the API can send in `flag` (a comma list). */
export const FLAG_LABEL: Record<string, string> = {
  rate_difference: "A bill rate is different from the GRN rate.",
  tax_split_check: "Check the tax split and the supplier GSTIN.",
  possible_duplicate: "Another bill from this supplier has the same date and total.",
};

/** All bills (any status), at most 500. The screen groups and searches them. */
export function useBills() {
  const api = useApi();
  return useQuery({
    queryKey: ["bills", "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/bills", {
        params: { query: { limit: 500 } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useBill(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["bills", "one", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/bills/{bill_id}", {
        params: { path: { bill_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** The GRN lines and charges of one supplier that a bill can still cover. */
export function useBillable(supplierId: number | null, enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: ["bills", "billable", supplierId],
    enabled: enabled && supplierId !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/bills/billable", {
        params: { query: { supplier_party_id: supplierId! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Every bill action. Each one refreshes the bill lists, the open bill, and the approval queue. */
export function useBillMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["bills"] }),
      client.invalidateQueries({ queryKey: ["approvals"] }),
    ]);
  const path = (id: number) => ({ params: { path: { bill_id: id } } });

  const create = useMutation({
    mutationFn: async ({ body, key }: { body: BillIn; key: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/bills", {
        body,
        headers: { "Idempotency-Key": key },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: BillIn }) => {
      const { data, error } = await api.PUT("/api/v1/purchasing/bills/{bill_id}", { ...path(id), body });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const submit = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/purchasing/bills/{bill_id}/submit", path(id));
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/bills/{bill_id}/cancel", {
        ...path(id),
        body: { reason },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  return { create, update, submit, cancel };
}
