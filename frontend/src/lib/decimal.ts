/**
 * Trim the zeros after the point of a decimal string, for an input that starts with a saved value:
 * "100.0000" → "100", "7.5000" → "7.5". A string without a point does not change ("100" stays "100").
 */
export function trimZeros(value: string): string {
  return value.includes(".") ? value.replace(/0+$/, "").replace(/\.$/, "") : value;
}
