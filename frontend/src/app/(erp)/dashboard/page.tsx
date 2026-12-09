import Link from "next/link";

import { GettingStarted } from "@/features/onboarding/getting-started";

export default function DashboardPage() {
  return (
    <div className="px-5 py-6 md:px-7">
      <h1 className="text-2xl font-[800]">Dashboard</h1>
      <p className="mt-2 max-w-prose text-sm text-muted">
        The configurable dashboard comes in a later phase. Open the{" "}
        <Link href="/approvals" className="font-[650] text-ink underline">
          approval queue
        </Link>{" "}
        to see documents that wait for you.
      </p>
      <GettingStarted />
    </div>
  );
}
