"use client";

import { LinkTabs } from "@/components/erp/page";
import { useMe } from "@/features/shell/use-me";

export type ModuleTab = {
  href: string;
  label: string;
  /** The permission that shows the tab. */ permission: string;
};

/**
 * The section tabs of a module (for example Orders, Receipts, Bills, Claims). A tab shows only when
 * the user has its permission. The tab of the open page always shows, so the header does not jump
 * while the permissions load. The API checks the permission again on every call.
 */
export function ModuleTabs({ tabs, active }: { tabs: ModuleTab[]; active: string }) {
  const { can, loaded } = useMe();
  const shown = tabs.filter((t) => t.href === active || (loaded && can(t.permission)));
  return <LinkTabs tabs={shown} active={active} />;
}
