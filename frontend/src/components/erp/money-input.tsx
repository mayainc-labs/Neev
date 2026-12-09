"use client";

import type { InputHTMLAttributes } from "react";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type" | "inputMode"> & {
  /** The value as a string. It is never turned into a number. */
  value: string;
  onChange: (value: string) => void;
};

/** Keep digits and one point, and at most `places` digits after the point. */
function clean(text: string, places: number): string {
  let out = "";
  let seenPoint = false;
  let after = 0;
  for (const ch of text) {
    if (ch >= "0" && ch <= "9") {
      if (seenPoint) {
        if (after >= places) continue;
        after += 1;
      }
      out += ch;
    } else if (ch === "." && !seenPoint) {
      seenPoint = true;
      out += ch;
    }
  }
  return out;
}

/** Tidy a typed value on blur: ".5" → "0.5", "007" → "7", "5." → "5". Empty stays empty. */
function tidy(text: string, padTo: number): string {
  if (text === "" || text === ".") return "";
  const [whole = "", frac = ""] = text.split(".");
  const w = whole.replace(/^0+(?=\d)/, "") || "0";
  const f = frac.padEnd(padTo, "0");
  return f ? `${w}.${f}` : w;
}

function DecimalInput({
  value,
  onChange,
  onBlur,
  className = "",
  places,
  padTo,
  ...rest
}: Props & { places: number; padTo: number }) {
  return (
    <input
      {...rest}
      type="text"
      inputMode="decimal"
      autoComplete="off"
      value={value}
      onChange={(e) => onChange(clean(e.target.value, places))}
      onBlur={(e) => {
        const next = tidy(value, padTo);
        if (next !== value) onChange(next);
        onBlur?.(e);
      }}
      className={`${className} text-right tabular-nums`}
    />
  );
}

/** A money field: digits and one point, 2 places, padded to 2 places on blur. The value is a string. */
export function MoneyInput(props: Props) {
  return <DecimalInput {...props} places={2} padTo={2} />;
}

/** A quantity field: digits and one point, up to 4 places. The value is a string. */
export function QtyInput(props: Props) {
  return <DecimalInput {...props} places={4} padTo={0} />;
}
