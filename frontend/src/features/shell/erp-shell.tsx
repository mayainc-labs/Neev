"use client";

import { useQuery } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";

import { AppRail } from "./app-rail";
import type { NavItem } from "./nav-items";
import { useMe } from "./use-me";

/** The rail with the user's modules and the live count of documents that wait for approval. */
export function ErpShell({ showUser }: { showUser: boolean }) {
  const api = useApi();
  const { can, loaded } = useMe();
  const canSeeQueue = loaded && can("approvals.view");
  const pending = useQuery({
    queryKey: ["approvals", "pending"],
    enabled: canSeeQueue,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/approvals", { params: { query: { status: "pending" } } });
      if (error) throw apiError(error);
      return data;
    },
    select: (rows) => rows.length,
  });
  // Until /me loads, show only the items that need no permission.
  const visible = (item: NavItem) => !item.permission || (loaded && can(item.permission));
  return <AppRail badges={{ "/approvals": pending.data ?? 0 }} showUser={showUser} visible={visible} />;
}
