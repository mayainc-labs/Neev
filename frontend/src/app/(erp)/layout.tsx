import { ErpShell } from "@/features/shell/erp-shell";
import { DESIGN_PREVIEW } from "@/lib/design-preview";

export default function ErpLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <ErpShell showUser={!DESIGN_PREVIEW} />
      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}
