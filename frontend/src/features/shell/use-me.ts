"use client";

import { useQuery } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";

/** The signed-in ERP user: roles and permission codes from the ERP database (not from Clerk). */
export function useMe() {
  const api = useApi();
  const query = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/me");
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 5 * 60_000,
  });
  const permissions = new Set(query.data?.permissions ?? []);
  /** True when the user has the permission. The API checks again; this only hides what cannot work. */
  const can = (code: string) => permissions.has("*") || permissions.has(code);
  return { me: query.data, can, loaded: query.isSuccess, query };
}
