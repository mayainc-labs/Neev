"use client";

import { useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { apiError, useApi } from "@/lib/api/client";

const noSubscribe = () => () => {};

/**
 * False while React hydrates server HTML, true after. The server never has the permissions, so a
 * part that hydrates late (inside Suspense) must still render as "not loaded" first, or the HTML
 * does not match.
 */
function useHydrated() {
  return useSyncExternalStore(
    noSubscribe,
    () => true,
    () => false,
  );
}

/** The signed-in ERP user: roles and permission codes from the ERP database (not from Clerk). */
export function useMe() {
  const hydrated = useHydrated();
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
  const ready = hydrated && query.isSuccess;
  const permissions = new Set(ready ? (query.data?.permissions ?? []) : []);
  /** True when the user has the permission. The API checks again; this only hides what cannot work. */
  const can = (code: string) => permissions.has("*") || permissions.has(code);
  return { me: ready ? query.data : undefined, can, loaded: ready, query };
}
