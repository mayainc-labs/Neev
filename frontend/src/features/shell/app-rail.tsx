"use client";

import { UserButton } from "@clerk/nextjs";
import { ChevronRight, Menu, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState, type CSSProperties } from "react";

import { FyLabel } from "@/components/erp/fy-label";
import { RailSkeleton } from "@/components/erp/skeleton";

import { NAV_ITEMS, type NavItem } from "./nav-items";
import { OrgSwitcher } from "./org-switcher";

const GROUPS: { id: NavItem["group"]; label: string }[] = [
  { id: undefined, label: "" },
  { id: "trade", label: "Trade" },
  { id: "books", label: "Books" },
  { id: "admin", label: "Admin" },
];

/** `--i` is the place of an item in the menu. The phone curtain uses it to show the items one after another. */
const order = (n: number) => ({ "--i": n }) as CSSProperties;

function NavList({
  badges,
  visible,
  onNavigate,
}: {
  badges: Record<string, number>;
  visible: (item: NavItem) => boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="flex flex-col">
      {GROUPS.filter((g) => NAV_ITEMS.some((i) => i.group === g.id && visible(i))).map((g, gi) => (
        <div key={g.label || "main"} className="flex flex-col">
          {g.label && (
            <p className="curtain-item label-mono px-5 pt-5 pb-1.5 text-rail-label" style={order(gi * 5)}>
              {g.label}
            </p>
          )}
          {NAV_ITEMS.filter((i) => i.group === g.id && visible(i)).map((item) => {
            const Icon = item.icon;
            const n = NAV_ITEMS.indexOf(item) + gi + 1;
            const active = pathname.startsWith(item.href);
            const base = "flex h-10 items-center gap-3 px-5 text-sm";
            if (!item.ready) {
              return (
                <span
                  key={item.href}
                  aria-disabled
                  style={order(n)}
                  className={`curtain-item ${base} cursor-not-allowed text-rail-text/50`}
                >
                  <Icon className="size-4" aria-hidden /> {item.label}
                  <span className="sr-only">(not built yet)</span>
                </span>
              );
            }
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                style={order(n)}
                className={`curtain-item ${base} transition-colors ${
                  active
                    ? "bg-rail-active font-[750] text-white"
                    : "text-rail-text hover:bg-rail-hover hover:text-white"
                }`}
              >
                <Icon className="size-4" aria-hidden />
                <span className="flex-1">{item.label}</span>
                {badges[item.href] ? (
                  <span className="rounded-xs bg-white px-1.5 text-xs font-[700] text-ink tabular-nums">
                    {badges[item.href]}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

/** The ink shell: a fixed rail on desktop, a top bar with a drawer on phones. */
export function AppRail({
  badges,
  showUser,
  visible = () => true,
  loading = false,
  accessError = false,
}: {
  badges: Record<string, number>;
  showUser: boolean;
  /** Which items the user can see (by permission). */
  visible?: (item: NavItem) => boolean;
  loading?: boolean;
  accessError?: boolean;
}) {
  const [open, setOpen] = useState(false);

  // While the phone menu is open: Escape closes it, and the page behind it does not scroll.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const root = document.documentElement;
    root.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      root.style.overflow = "";
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);
  const brand = (
    <span className="flex items-center gap-2.5">
      <Image
        src="/assets/logo.svg"
        alt="Neev"
        width={47}
        height={43}
        unoptimized
        className="h-auto w-[30px] brightness-0 invert"
      />
      <Image
        src="/assets/logo-text.svg"
        alt=""
        width={72}
        height={27}
        unoptimized
        className="hidden h-auto w-[72px] brightness-0 invert lg:block"
      />
    </span>
  );
  return (
    <>
      <aside className="sticky top-0 hidden h-dvh w-[232px] shrink-0 flex-col bg-rail py-5 text-white lg:flex">
        <div className="px-5 pb-4">{brand}</div>
        <OrgSwitcher />
        {loading ? (
          <RailSkeleton />
        ) : accessError ? (
          <p role="alert" className="px-5 text-sm text-rail-text">
            Your access did not load. Refresh the page.
          </p>
        ) : (
          <Suspense fallback={<RailSkeleton />}>
            <NavList badges={badges} visible={visible} />
          </Suspense>
        )}
        <div className="mt-auto flex items-center gap-3 px-5 pt-4 text-sm text-rail-text">
          {showUser && (
            <Suspense fallback={<span className="block size-8 bg-rail-hover" aria-label="Loading account" />}>
              <UserButton />
            </Suspense>
          )}
          <span>
            <FyLabel />
          </span>
        </div>
      </aside>

      <div className="sticky top-0 z-50 flex h-12 items-center justify-between bg-rail px-4 text-white lg:hidden">
        {brand}
        <button
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
          aria-controls="phone-menu"
          onClick={() => setOpen(!open)}
          data-open={open}
          className="menu-toggle grid size-10 place-items-center [&>svg]:col-start-1 [&>svg]:row-start-1"
        >
          <Menu className="menu-icon-open size-5" aria-hidden />
          <X className="menu-icon-close size-5" aria-hidden />
        </button>
      </div>
      <div
        id="phone-menu"
        data-open={open}
        inert={!open}
        className="curtain fixed inset-x-0 top-12 bottom-0 z-50 flex flex-col overflow-auto bg-rail pb-6 text-white lg:hidden"
      >
        <div className="pt-4">
          <OrgSwitcher />
        </div>
        {loading ? (
          <RailSkeleton />
        ) : accessError ? (
          <p role="alert" className="px-5 text-sm text-rail-text">
            Your access did not load. Refresh the page.
          </p>
        ) : (
          <Suspense fallback={<RailSkeleton />}>
            <NavList badges={badges} visible={visible} onNavigate={() => setOpen(false)} />
          </Suspense>
        )}
        {showUser && (
          <section aria-label="Account" className="curtain-item mt-auto px-5 pt-4">
            <div className="relative border-y border-white/15">
              <Suspense
                fallback={<span className="block h-12 w-full bg-rail-hover" aria-label="Loading account" />}
              >
                <UserButton
                  showName
                  appearance={{
                    elements: {
                      rootBox: "!block !w-full",
                      userButtonBox: "!w-full",
                      userButtonTrigger:
                        "!flex !min-h-12 !w-full !justify-start !gap-3 !rounded-none !px-2 !pr-10 hover:!bg-rail-hover",
                      userButtonOuterIdentifier: "!min-w-0 !truncate !text-sm !text-white",
                    },
                  }}
                />
              </Suspense>
              <ChevronRight
                className="pointer-events-none absolute right-2 top-1/2 size-4 -translate-y-1/2 text-rail-text"
                aria-hidden
              />
            </div>
          </section>
        )}
      </div>
    </>
  );
}
