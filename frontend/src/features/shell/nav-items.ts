import {
  BookOpen,
  Building2,
  Settings,
  Users,
  Boxes,
  ChartColumn,
  Landmark,
  LayoutDashboard,
  PackagePlus,
  Receipt,
  Stamp,
  Truck,
  Wallet,
  type LucideIcon,
} from "lucide-react";

// One entry for each module. `ready: false` shows the module as not built yet.
export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  ready: boolean;
  group?: "trade" | "books" | "admin";
  /** The permission that shows the item. Without it, every signed-in user sees the item. */
  permission?: string;
};

export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, ready: true },
  { href: "/approvals", label: "Approvals", icon: Stamp, ready: true, permission: "approvals.view" },
  {
    href: "/parties",
    label: "Parties",
    icon: Users,
    ready: true,
    group: "trade",
    permission: "parties.view",
  },
  {
    href: "/catalog",
    label: "Catalog",
    icon: Building2,
    ready: true,
    group: "trade",
    permission: "catalog.view",
  },
  {
    href: "/purchasing",
    label: "Purchasing",
    icon: PackagePlus,
    ready: true,
    group: "trade",
    permission: "purchasing.view",
  },
  {
    href: "/logistics",
    label: "Logistics",
    icon: Truck,
    ready: true,
    group: "trade",
    permission: "logistics.view",
  },
  {
    href: "/inventory",
    label: "Inventory",
    icon: Boxes,
    ready: true,
    group: "trade",
    permission: "inventory.view",
  },
  { href: "/sales", label: "Sales", icon: Receipt, ready: false, group: "trade" },
  { href: "/accounting", label: "Accounting", icon: BookOpen, ready: false, group: "books" },
  { href: "/expenses", label: "Expenses", icon: Wallet, ready: false, group: "books" },
  { href: "/tax", label: "GST registers", icon: Landmark, ready: false, group: "books" },
  { href: "/reporting", label: "Reports", icon: ChartColumn, ready: false, group: "books" },
  { href: "/settings", label: "Settings", icon: Settings, ready: true, group: "admin" },
];
