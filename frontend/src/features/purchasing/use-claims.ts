"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type Claim = S["ClaimOut"];
export type ClaimStatus = Claim["status"];

/** All claims (any status), at most 500. The screen groups and searches them. */
export function useClaims() {
  const api = useApi();
  return useQuery({
    queryKey: ["claims", "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/claims", {
        params: { query: { limit: 500 } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useClaim(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["claims", "one", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchasing/claims/{claim_id}", {
        params: { path: { claim_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** Ask to write off a claim. The request goes to the approval queue. */
export function useWriteOff() {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, amount, reason }: { id: number; amount: string; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/purchasing/claims/{claim_id}/write-offs", {
        params: { path: { claim_id: id } },
        body: { amount, reason },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["claims"] }),
        client.invalidateQueries({ queryKey: ["approvals"] }),
      ]),
  });
}
