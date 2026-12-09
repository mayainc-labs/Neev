"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect } from "react";

import { DevUserPicker } from "@/features/welcome/dev-user-picker";

import { getActiveOrg, setActiveOrg } from "@/lib/active-org";
import { apiError, useApi } from "@/lib/api/client";

/** The organisations of the signed-in user. Not in one organisation, so it never sends a stale choice. */
export function useMyOrganizations() {
  const api = useApi();
  return useQuery({
    queryKey: ["my-organizations"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/me/organizations");
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 5 * 60_000,
  });
}

function switchTo(id: number) {
  setActiveOrg(id);
  // A full load clears every cached answer of the old organisation. A client-side push would keep them.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/dashboard");
}

/**
 * The name of the current organisation, and a list to change it when the user has more than one.
 * It also repairs a stored choice that is no longer valid.
 */
export function OrgSwitcher() {
  const { data: orgs } = useMyOrganizations();

  useEffect(() => {
    if (!orgs) return;
    const stored = getActiveOrg();
    const valid = orgs.some((o) => String(o.id) === stored);
    if (stored && !valid) {
      setActiveOrg(null);
      if (orgs.length > 1) switchTo(orgs[0].id);
      else window.location.reload();
    } else if (!stored && orgs.length > 1) {
      switchTo(orgs[0].id);
    }
  }, [orgs]);

  if (!orgs || orgs.length === 0) return null;
  const current = orgs.find((o) => String(o.id) === getActiveOrg()) ?? orgs[0];
  const footer = (
    <div className="mt-1.5 flex flex-col gap-1.5">
      <Link
        href="/welcome"
        className="text-[12px] text-rail-label underline-offset-2 hover:text-white hover:underline"
      >
        Businesses and invitations
      </Link>
      <DevUserPicker className="flex-col !items-stretch text-rail-label" />
    </div>
  );
  if (orgs.length === 1) {
    return (
      <div className="px-5 pb-3">
        <p className="truncate text-[13px] font-[650] text-rail-text">{current.name}</p>
        {footer}
      </div>
    );
  }
  return (
    <div className="px-5 pb-3">
      <label htmlFor="org-switcher" className="sr-only">
        Organisation
      </label>
      <select
        id="org-switcher"
        value={current.id}
        onChange={(e) => switchTo(Number(e.target.value))}
        className="h-9 w-full truncate rounded-sm border border-white/20 bg-rail px-2 text-[13px] font-[650] text-white hover:bg-rail-hover max-lg:h-11"
      >
        {orgs.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
      {footer}
    </div>
  );
}
