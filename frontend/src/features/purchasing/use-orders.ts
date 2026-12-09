"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type OrderSummary = S["OrderSummary"];
export type Order = S["OrderOut"];
export type OrderIn = S["OrderIn"];
export type OrderLineIn = S["OrderLineIn"];
export type OrderStatus = OrderSummary["status"];
export type Inclusion = NonNullable<OrderLineIn["freight_inclusion"]>;

export const INCLUSION_LABEL: Record<Inclusion, string> = {
  included: "Included",
  separate: "Separate",
  not_applicable: "Not applicable",
};

/** All orders (any status), at most 500. The screen groups and searches them. */
export function useOrders() {
  const api = useApi();
  return useQuery({
    queryKey: ["orders", "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/orders", {
        params: { query: { limit: 500 } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useOrder(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["orders", "one", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/orders/{order_id}", {
        params: { path: { order_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Every order action. Each one refreshes the order lists, the open order, and the approval queue. */
export function useOrderMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["orders"] }),
      client.invalidateQueries({ queryKey: ["approvals"] }),
    ]);
  const path = (id: number) => ({ params: { path: { order_id: id } } });

  const create = useMutation({
    mutationFn: async ({ body, key }: { body: OrderIn; key: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/orders", {
        body,
        headers: { "Idempotency-Key": key },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: OrderIn }) => {
      const { data, error } = await api.PUT("/api/v1/purchasing/orders/{order_id}", { ...path(id), body });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const submit = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/purchasing/orders/{order_id}/submit", path(id));
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const confirm = useMutation({
    mutationFn: async ({
      id,
      reference,
      confirmed_on,
    }: {
      id: number;
      reference: string;
      confirmed_on: string;
    }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/orders/{order_id}/confirm", {
        ...path(id),
        body: { reference, confirmed_on },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const close = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/orders/{order_id}/close", {
        ...path(id),
        body: { reason },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/orders/{order_id}/cancel", {
        ...path(id),
        body: { reason },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  return { create, update, submit, confirm, close, cancel };
}
