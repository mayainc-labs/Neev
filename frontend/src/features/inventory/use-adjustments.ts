"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type Adjustment = S["AdjustmentOut"];
export type AdjustmentIn = S["AdjustmentIn"];
export type AdjustmentLine = S["AdjustmentLineOut"];

/** All adjustments (any status). The list endpoint has no paging: the screen groups and searches them. */
export function useAdjustments() {
  const api = useApi();
  return useQuery({
    queryKey: ["adjustments", "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/adjustments");
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useAdjustment(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["adjustments", "one", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/adjustments/{adjustment_id}", {
        params: { path: { adjustment_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Every adjustment action. Each one refreshes the lists, the open document, and the approval queue. */
export function useAdjustmentMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["adjustments"] }),
      client.invalidateQueries({ queryKey: ["approvals"] }),
    ]);
  const path = (id: number) => ({ params: { path: { adjustment_id: id } } });

  const create = useMutation({
    mutationFn: async ({ body, key }: { body: AdjustmentIn; key: string }) => {
      const { data, error } = await api.POST("/api/v1/inventory/adjustments", {
        body,
        headers: { "Idempotency-Key": key },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: AdjustmentIn }) => {
      const { data, error } = await api.PUT("/api/v1/inventory/adjustments/{adjustment_id}", {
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
      const { data, error } = await api.POST(
        "/api/v1/inventory/adjustments/{adjustment_id}/submit",
        path(id),
      );
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/inventory/adjustments/{adjustment_id}/cancel", {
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
