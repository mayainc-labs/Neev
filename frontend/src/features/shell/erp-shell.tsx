"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { pendingApprovalsQuery } from "@/features/approvals/use-approvals";
import { useApi } from "@/lib/api/client";

import { AppRail } from "./app-rail";
import { useMyOrganizations } from "./org-switcher";
import type { NavItem } from "./nav-items";
import { useMe } from "./use-me";

/** The rail with the user's modules and the live count of documents that wait for approval. */
export function ErpShell({ showUser }: { showUser: boolean }) {
  const api = useApi();
  const router = useRouter();
  const orgs = useMyOrganizations();
  // A person without a business goes to the welcome screen (accept an invitation, or register).
  useEffect(() => {
    if (orgs.data && orgs.data.length === 0) router.replace("/welcome");
  }, [orgs.data, router]);
  const { can, loaded, query } = useMe();
  const canSeeQueue = loaded && can("approvals.view");
  const pending = useQuery({
    ...pendingApprovalsQuery(api),
    enabled: canSeeQueue,
    select: (rows) => rows.length,
  });
  const visible = (item: NavItem) => !item.permission || (loaded && can(item.permission));
  return (
    <AppRail
      badges={{ "/approvals": pending.data ?? 0 }}
      showUser={showUser}
      visible={visible}
      loading={!loaded && !query.isError}
      accessError={query.isError}
    />
  );
}
