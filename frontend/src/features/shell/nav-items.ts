import {
  BookOpen,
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
  group?: "trade" | "books";
};

export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, ready: true },
  { href: "/approvals", label: "Approvals", icon: Stamp, ready: true },
  { href: "/purchasing", label: "Purchasing", icon: PackagePlus, ready: false, group: "trade" },
  { href: "/logistics", label: "Logistics", icon: Truck, ready: false, group: "trade" },
  { href: "/inventory", label: "Inventory", icon: Boxes, ready: false, group: "trade" },
  { href: "/sales", label: "Sales", icon: Receipt, ready: false, group: "trade" },
  { href: "/accounting", label: "Accounting", icon: BookOpen, ready: false, group: "books" },
  { href: "/expenses", label: "Expenses", icon: Wallet, ready: false, group: "books" },
  { href: "/tax", label: "GST registers", icon: Landmark, ready: false, group: "books" },
  { href: "/reporting", label: "Reports", icon: ChartColumn, ready: false, group: "books" },
];
