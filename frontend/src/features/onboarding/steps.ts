/** The text and the screen of each checklist step. FastAPI gives the key, the order, and "done". */
export const STEP_TEXT: Record<string, { title: string; detail: string; href: string }> = {
  company: {
    title: "Enter the company and its GSTIN",
    detail: "Settings → Company. The GSTIN goes on every document.",
    href: "/settings",
  },
  financial_year: {
    title: "Open the financial year",
    detail: "Settings → Periods. Documents need an open year and month.",
    href: "/settings",
  },
  yards: {
    title: "Add your yards",
    detail: "Settings → Locations. Stock is kept for each yard.",
    href: "/settings",
  },
  users: {
    title: "Invite your team and give roles",
    detail: "Settings → Users. A new user starts disabled until you give a role.",
    href: "/settings",
  },
  items: {
    title: "Add the items that you buy and sell",
    detail: "Make a product first, then its items (size, brand, or mark).",
    href: "/catalog",
  },
  parties: {
    title: "Add suppliers, customers, and transporters",
    detail: "One record for each company or person.",
    href: "/parties",
  },
  first_order: {
    title: "Make your first purchase order",
    detail: "The item, the quantity, and the rate with a supplier.",
    href: "/purchasing/orders?new=1",
  },
  first_trip: {
    title: "Record the truck trip",
    detail: "The vehicle, the load, and the freight.",
    href: "/logistics/trips?new=1",
  },
  first_receipt: {
    title: "Receive the goods",
    detail: "Count what the truck brought and record the breakage.",
    href: "/purchasing/receipts?new=1",
  },
  first_approval: {
    title: "Approve a document",
    detail: "Documents wait in the approval queue until you decide.",
    href: "/approvals",
  },
};
