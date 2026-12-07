// "Weight is value": the font weight of an amount grows with its size on one fixed log scale.
// ₹5,000 or less → 320; ₹5,00,000 or more → 900. This covers the real range of the business. The scale is fixed so the same amount
// always has the same weight on every screen.

const MIN_RUPEES = 5_000;
const MAX_RUPEES = 5_00_000;
const MIN_WEIGHT = 320;
const MAX_WEIGHT = 900;

/** Font weight for an amount given as a decimal string (for example "184500.00"). */
export function weightForAmount(amount: string): number {
  const value = Math.abs(Number(amount));
  if (!Number.isFinite(value) || value <= MIN_RUPEES) return MIN_WEIGHT;
  if (value >= MAX_RUPEES) return MAX_WEIGHT;
  const t = (Math.log10(value) - Math.log10(MIN_RUPEES)) / (Math.log10(MAX_RUPEES) - Math.log10(MIN_RUPEES));
  return Math.round(MIN_WEIGHT + t * (MAX_WEIGHT - MIN_WEIGHT));
}

// Waiting time is an exact-length bar: 3 px for each hour, up to 48 hours.
export const WAIT_PX_PER_HOUR = 3;
export const WAIT_MAX_HOURS = 48;

export function waitBarWidth(hours: number): number {
  return Math.min(Math.max(hours, 0), WAIT_MAX_HOURS) * WAIT_PX_PER_HOUR;
}

/** "40 min", "6 h", "2 d 3 h". */
export function formatWait(hours: number): string {
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
  if (hours < 24) return `${Math.floor(hours)} h`;
  const d = Math.floor(hours / 24);
  const h = Math.floor(hours % 24);
  return h ? `${d} d ${h} h` : `${d} d`;
}
