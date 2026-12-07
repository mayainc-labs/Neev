import { SAMPLE_PENDING } from "@/features/approvals/sample-data";
import { AppRail } from "@/features/shell/app-rail";
import { DESIGN_PREVIEW } from "@/lib/design-preview";

export default function ErpLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // Sample count until the approvals API exists.
  const pending = SAMPLE_PENDING.filter((d) => d.status === "pending_approval").length;
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <AppRail badges={{ "/approvals": pending }} showUser={!DESIGN_PREVIEW} />
      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}
