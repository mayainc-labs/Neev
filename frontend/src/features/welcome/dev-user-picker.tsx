"use client";

import { DEV_AUTH_USERS, devUser, setDevUser } from "@/lib/api/client";
import { setActiveOrg } from "@/lib/active-org";

/** Local development only: act as another person of NEXT_PUBLIC_DEV_AUTH_USER. Hidden in production. */
export function DevUserPicker({ className = "" }: { className?: string }) {
  if (DEV_AUTH_USERS.length < 2) return null;
  return (
    <label className={`flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] ${className}`}>
      <span className="label-mono shrink-0">Act as</span>
      <select
        value={devUser()}
        onChange={(e) => {
          setDevUser(e.target.value);
          setActiveOrg(null);
          // A full load: every cached answer belongs to the old person.
          // eslint-disable-next-line @next/next/no-location-assign-relative-destination
          window.location.assign("/welcome");
        }}
        className="h-8 max-w-full min-w-0 rounded-sm border border-current/30 bg-transparent px-1.5"
      >
        {DEV_AUTH_USERS.map((email) => (
          <option key={email} value={email} className="text-ink">
            {email}
          </option>
        ))}
      </select>
    </label>
  );
}
