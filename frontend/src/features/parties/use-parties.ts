"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type Party = components["schemas"]["PartyOut"];
export type PartyDetail = components["schemas"]["PartyDetailOut"];
export type PartyIn = components["schemas"]["PartyIn"];
export type PartyKind = PartyIn["kinds"][number];

export const KIND_LABEL: Record<PartyKind, string> = {
  customer: "Customer",
  supplier: "Supplier",
  transporter: "Transporter",
  labour_contractor: "Labour contractor",
  employee: "Employee",
  associate: "Associate",
};

export function useParties(kind: PartyKind | "all", q: string) {
  const api = useApi();
  return useQuery({
    queryKey: ["parties", kind, q],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/parties", {
        params: { query: { kind: kind === "all" ? undefined : kind, q: q || undefined, limit: 500 } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useParty(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["party", id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/parties/{party_id}", {
        params: { path: { party_id: id! } },
      });
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function usePartyMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () =>
    client
      .invalidateQueries({ queryKey: ["parties"] })
      .then(() => client.invalidateQueries({ queryKey: ["party"] }));
  const create = useMutation({
    mutationFn: async (body: PartyIn) => {
      const { data, error } = await api.POST("/api/v1/parties", {
        body,
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const addGstin = useMutation({
    mutationFn: async ({
      partyId,
      gstin,
      billing_address,
    }: {
      partyId: number;
      gstin: string;
      billing_address: string;
    }) => {
      const { error } = await api.POST("/api/v1/parties/{party_id}/gstins", {
        params: { path: { party_id: partyId } },
        body: { gstin, billing_address },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const addSite = useMutation({
    mutationFn: async ({ partyId, name, address }: { partyId: number; name: string; address: string }) => {
      const { error } = await api.POST("/api/v1/parties/{party_id}/sites", {
        params: { path: { party_id: partyId } },
        body: { name, address, state_code: "", contact_name: "", contact_phone: "" },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const setActive = useMutation({
    mutationFn: async ({ partyId, active }: { partyId: number; active: boolean }) => {
      const { error } = await api.PATCH("/api/v1/parties/{party_id}", {
        params: { path: { party_id: partyId } },
        body: { active },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { create, addGstin, addSite, setActive };
}
