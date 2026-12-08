import type { ApiError } from "@/lib/api/client";

/**
 * Find the line that an API refusal is about. The API names a line in two ways:
 * a message that starts with "Line 3:" (a business rule, for `lines` only), or a validation field
 * such as "lines.2.quantity" (the `collection` is the first part, "lines" or "charges").
 * Returns the line index from 0, or null when the error is not about one line.
 * `message` is the text without the "Line 3:" prefix.
 */
export function errorLine(
  error: ApiError | Error | null,
  collection: "lines" | "charges" = "lines",
): { index: number | null; message: string } {
  if (!error) return { index: null, message: "" };
  const field = "field" in error ? String((error as ApiError).field) : "";
  const byField = new RegExp(`^${collection}\\.(\\d+)`).exec(field);
  if (byField) return { index: Number(byField[1]), message: error.message };
  if (collection === "lines") {
    const byText = /^Line (\d+):\s*([\s\S]*)$/.exec(error.message);
    if (byText) return { index: Number(byText[1]) - 1, message: byText[2] };
  }
  return { index: null, message: error.message };
}
