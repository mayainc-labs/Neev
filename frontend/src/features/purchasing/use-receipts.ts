"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type ReceiptSummary = S["ReceiptSummary"];
export type Receipt = S["ReceiptOut"];
export type ReceiptLine = S["ReceiptLineOut"];
export type ReceiptIn = S["ReceiptIn"];
export type ReceiptLineIn = S["ReceiptLineIn"];
export type LineCostIn = S["LineCostIn"];
export type ReceivableTrip = S["ReceivableTripOut"];
export type OpenOrderLine = S["OpenOrderLineOut"];
export type LandedCost = S["LandedCostOut"];
export type DocumentKind = ReceiptIn["supplier_document_kind"];
export type ClaimParty = NonNullable<ReceiptLineIn["claim_party"]>;
export type Trip = S["TripOut"];

export const DOCUMENT_KIND_CHOICES: { value: DocumentKind; label: string }[] = [
  { value: "gst_invoice", label: "GST invoice" },
  { value: "other_commercial_document", label: "Other document" },
  { value: "none", label: "No document" },
];

export const CLAIM_PARTY_LABEL: Record<ClaimParty, string> = {
  supplier: "Supplier",
  transporter: "Transporter",
};

/** All receipts (any status), at most 500. The screen groups and searches them. */
export function useReceipts() {
  const api = useApi();
  return useQuery({
    queryKey: ["receipts", "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/receipts", {
        params: { query: { limit: 500 } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useReceipt(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["receipts", "one", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/receipts/{receipt_id}", {
        params: { path: { receipt_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** The landed cost that the API works out for a receipt. The screen shows it and does not compute it. */
export function useLandedCost(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["receipts", "landed-cost", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/receipts/{receipt_id}/landed-cost", {
        params: { path: { receipt_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Trips that can take a new receipt (open, with no live receipt). */
export function useReceivableTrips() {
  const api = useApi();
  return useQuery({
    queryKey: ["receipts", "receivable-trips"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/receivable-trips");
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** One trip, for its lines and charges. */
export function useTrip(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["trips", "one", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/logistics/trips/{trip_id}", {
        params: { path: { trip_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Lines of approved or confirmed orders. The form picks the lines for each item on the client. */
export function useOpenOrderLines() {
  const api = useApi();
  return useQuery({
    queryKey: ["receipts", "order-lines"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/order-lines", {
        params: { query: { open: true, limit: 500 } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Every receipt action. Each one refreshes the receipt lists, the open receipt, the trips, and the approval queue. */
export function useReceiptMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["receipts"] }),
      client.invalidateQueries({ queryKey: ["trips"] }),
      client.invalidateQueries({ queryKey: ["orders"] }),
      client.invalidateQueries({ queryKey: ["approvals"] }),
    ]);
  const path = (id: number) => ({ params: { path: { receipt_id: id } } });

  const create = useMutation({
    mutationFn: async ({ body, key }: { body: ReceiptIn; key: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/receipts", {
        body,
        headers: { "Idempotency-Key": key },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: ReceiptIn }) => {
      const { data, error } = await api.PUT("/api/v1/purchasing/receipts/{receipt_id}", {
        ...path(id),
        body,
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const submit = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/purchasing/receipts/{receipt_id}/submit", path(id));
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/receipts/{receipt_id}/cancel", {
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
