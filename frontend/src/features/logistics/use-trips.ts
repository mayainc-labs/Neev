"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type TripSummary = S["TripListOut"];
export type Trip = S["TripOut"];
export type TripIn = S["TripIn"];
export type TripLineIn = S["TripLineIn"];
export type TripChargeIn = S["TripChargeIn"];
export type TripKind = TripSummary["kind"];
export type ChargeKind = TripChargeIn["charge_kind"];
export type RateBasis = TripChargeIn["basis"];
export type AllocationMethod = NonNullable<TripChargeIn["allocation_method"]>;

export const KIND_LABEL: Record<TripKind, string> = {
  purchase: "Purchase",
  direct: "Direct delivery",
  transfer: "Transfer",
  outbound: "Outbound",
  return: "Return to yard",
};
export const CHARGE_LABEL: Record<ChargeKind, string> = {
  freight: "Freight",
  trip_charge: "Trip charge",
  unloading_labour: "Unloading labour",
  other: "Other",
};
export const BASIS_LABEL: Record<RateBasis, string> = {
  per_trip: "Per trip",
  per_unit: "Per unit",
  per_kg: "Per kg",
};
export const ALLOCATION_LABEL: Record<AllocationMethod, string> = {
  weight: "By weight",
  quantity: "By quantity",
  value: "By value",
  manual: "Manual",
};

/** All trips (any status), at most 500. The screen groups and searches them. */
export function useTrips() {
  const api = useApi();
  return useQuery({
    queryKey: ["trips", "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/logistics/trips", { params: { query: { limit: 500 } } });
      if (error) throw apiError(error);
      return data;
    },
  });
}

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

/** The goods receipt that holds a locked trip (for "Locked by GRN-…"). Not cancelled or rejected. */
export function useTripReceipt(tripId: number, enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: ["trips", "receipt", tripId],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/receipts", {
        params: { query: { trip_id: tripId } },
      });
      if (error) throw apiError(error);
      return data.find((r) => r.status !== "cancelled" && r.status !== "rejected") ?? null;
    },
  });
}

export function useTripMutations() {
  const api = useApi();
  const client = useQueryClient();
  // A trip change can change what the receipt screen offers, so refresh the receivable trips too.
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["trips"] }),
      client.invalidateQueries({ queryKey: ["receivable-trips"] }),
    ]);
  const create = useMutation({
    mutationFn: async ({ body, key }: { body: TripIn; key: string }) => {
      const { data, error } = await api.POST("/api/v1/logistics/trips", {
        body,
        headers: { "Idempotency-Key": key },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: TripIn }) => {
      const { data, error } = await api.PUT("/api/v1/logistics/trips/{trip_id}", {
        params: { path: { trip_id: id } },
        body,
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/logistics/trips/{trip_id}/cancel", {
        params: { path: { trip_id: id } },
        body: { reason },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  return { create, update, cancel };
}
