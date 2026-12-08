"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type FinancialYear = S["FinancialYearOut"];
export type Period = S["PeriodOut"];
export type ErpUser = S["UserOut"];
export type Location = S["LocationOut"];
export type LocationIn = S["LocationIn"];
export type AuditRow = S["AuditOut"];

export function useCompany() {
  const api = useApi();
  const company = useQuery({
    queryKey: ["settings", "company"],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/company");
      if (error) throw apiError(error);
      return data;
    },
  });
  const gstins = useQuery({
    queryKey: ["settings", "gstins"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/gst-registrations");
      if (error) throw apiError(error);
      return data;
    },
  });
  return { company, gstins };
}

export function useYears() {
  const api = useApi();
  const client = useQueryClient();
  const years = useQuery({
    queryKey: ["settings", "years"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/financial-years");
      if (error) throw apiError(error);
      return data;
    },
  });
  const refresh = () => client.invalidateQueries({ queryKey: ["settings", "years"] });
  const close = useMutation({
    mutationFn: async (periodId: number) => {
      const { error } = await api.POST("/api/v1/platform/periods/{period_id}/close", {
        params: { path: { period_id: periodId } },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const reopen = useMutation({
    mutationFn: async ({ periodId, reason }: { periodId: number; reason: string }) => {
      const { error } = await api.POST("/api/v1/platform/periods/{period_id}/reopen", {
        params: { path: { period_id: periodId } },
        body: { reason },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { years, close, reopen };
}

export function useUsers(enabled: boolean) {
  const api = useApi();
  const client = useQueryClient();
  const users = useQuery({
    queryKey: ["settings", "users"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/users");
      if (error) throw apiError(error);
      return data;
    },
  });
  const roles = useQuery({
    queryKey: ["settings", "roles"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/roles");
      if (error) throw apiError(error);
      return data;
    },
  });
  const refresh = () => client.invalidateQueries({ queryKey: ["settings", "users"] });
  const setRoles = useMutation({
    mutationFn: async ({ userId, roles }: { userId: number; roles: string[] }) => {
      const { error } = await api.PUT("/api/v1/platform/users/{user_id}/roles", {
        params: { path: { user_id: userId } },
        body: { roles },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const setStatus = useMutation({
    mutationFn: async ({ userId, status }: { userId: number; status: ErpUser["status"] }) => {
      const { error } = await api.PATCH("/api/v1/platform/users/{user_id}", {
        params: { path: { user_id: userId } },
        body: { status },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { users, roles, setRoles, setStatus };
}

export function useLocations() {
  const api = useApi();
  const client = useQueryClient();
  const locations = useQuery({
    queryKey: ["settings", "locations"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/locations");
      if (error) throw apiError(error);
      return data;
    },
  });
  const create = useMutation({
    mutationFn: async (body: LocationIn) => {
      const { error } = await api.POST("/api/v1/inventory/locations", { body });
      if (error) throw apiError(error);
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["settings", "locations"] }),
  });
  return { locations, create };
}

const PAGE = 50;

/** The audit trail, newest first, 50 rows a page. */
export function useAudit(enabled: boolean) {
  const api = useApi();
  return useInfiniteQuery({
    queryKey: ["settings", "audit"],
    enabled,
    initialPageParam: undefined as number | undefined,
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/api/v1/platform/audit", {
        params: { query: { limit: PAGE, before_id: pageParam } },
      });
      if (error) throw apiError(error);
      return data;
    },
    getNextPageParam: (last) => (last.length === PAGE ? last[last.length - 1].id : undefined),
  });
}
