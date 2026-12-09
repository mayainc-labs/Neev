"use client";

import { CircleHelp } from "lucide-react";

/** The "?" button that opens the guided tour of a screen again. */
export function TourButton({
  onClick,
  label = "Show the guided tour",
}: {
  onClick: () => void;
  label?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="inline-flex size-8 items-center justify-center rounded-sm border border-transparent text-ink-2 hover:border-rule hover:text-ink max-md:size-11"
    >
      <CircleHelp className="size-4.5" aria-hidden />
    </button>
  );
}
