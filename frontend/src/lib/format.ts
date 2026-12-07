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

const ZERO = BigInt(0);
const ONE = BigInt(1);
const HUNDRED = BigInt(100);

/** Exact sum of decimal money strings (2 places) without floating point. Returns "1234.50". */
export function sumMoney(values: string[]): string {
  const paise = values.reduce((acc, v) => {
    const [r, p = ""] = v.split(".");
    const sign = r.startsWith("-") ? -ONE : ONE;
    return acc + sign * (BigInt(r.replace("-", "")) * HUNDRED + BigInt((p + "00").slice(0, 2)));
  }, ZERO);
  const neg = paise < ZERO;
  const abs = neg ? -paise : paise;
  return `${neg ? "-" : ""}${abs / HUNDRED}.${(abs % HUNDRED).toString().padStart(2, "0")}`;
}

/** Exact compare of two decimal money strings. Returns -1, 0, or 1. */
export function compareMoney(a: string, b: string): number {
  const diff = sumMoney([a, b.startsWith("-") ? b.slice(1) : `-${b}`]);
  return diff === "0.00" ? 0 : diff.startsWith("-") ? -1 : 1;
}
