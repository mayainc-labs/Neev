// Indian number, money, and date formats. Use these functions on every screen.
// Values arrive from the API as strings (Decimal). Do not convert money to a float for arithmetic.

const moneyFormat = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const qtyFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 4 });

/** Format a decimal string for display only: "12345678.5" → "₹1,23,45,678.50". */
export function formatMoney(value: string): string {
  return moneyFormat.format(Number(value));
}

/** Format a quantity for display only: "12500" → "12,500". */
export function formatQty(value: string): string {
  return qtyFormat.format(Number(value));
}

/** Format an ISO date (YYYY-MM-DD) as DD-MM-YYYY. */
export function formatDate(isoDate: string): string {
  const [y, m, d] = isoDate.slice(0, 10).split("-");
  return `${d}-${m}-${y}`;
}
