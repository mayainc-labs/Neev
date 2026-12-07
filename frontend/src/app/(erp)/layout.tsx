import Link from "next/link";
import { UserButton } from "@clerk/nextjs";
import { Suspense } from "react";

import { NAV_ITEMS } from "@/features/shell/nav-items";

export default function ErpLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <div className="flex min-h-screen">
      <nav className="w-56 border-r p-4" aria-label="Main">
        <p className="mb-4 font-semibold">BricksPrime ERP</p>
        <ul className="space-y-1">
          {NAV_ITEMS.map((item) => (
            <li key={item.href}>
              <Link href={item.href}>{item.label}</Link>
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex-1">
        <header className="flex justify-end border-b p-3">
          <Suspense fallback={null}>
            <UserButton />
          </Suspense>
        </header>
        <main className="p-6">{children}</main>
      </div>
    </div>
  );
}
