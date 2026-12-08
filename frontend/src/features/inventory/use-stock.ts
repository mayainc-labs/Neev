"use client";

import { useQuery } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type YardStock = components["schemas"]["StockBalanceOut"];
export type TransitStock = components["schemas"]["TransitLotBalanceOut"];

export function useYardStock() {
  const api = useApi();
  return useQuery({
    queryKey: ["stock", "yards"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/stock");
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useTransitStock() {
  const api = useApi();
  return useQuery({
    queryKey: ["stock", "in-transit"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/stock/in-transit");
      if (error) throw apiError(error);
      return data;
    },
  });
}
