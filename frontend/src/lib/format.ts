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

const timeParts = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** Format a UTC timestamp as DD-MM-YYYY HH:mm in India time. */
export function formatDateTime(iso: string): string {
  const p = Object.fromEntries(timeParts.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.day}-${p.month}-${p.year} ${p.hour}:${p.minute}`;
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

/** The Indian financial year (1 April to 31 March) of a date, as "2026-27". */
export function financialYear(day: Date = new Date()): string {
  const start = day.getMonth() >= 3 ? day.getFullYear() : day.getFullYear() - 1;
  return `${start}-${String((start + 1) % 100).padStart(2, "0")}`;
}

/** Today's date in India as an ISO date (YYYY-MM-DD). It reads the clock: call it in an effect, an event, or a state initialiser inside <Suspense>. */
export function todayIso(): string {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
}
