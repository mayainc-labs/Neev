"use client";

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";

/** The close time in globals.css (.panel-slot). Keep the two the same. */
const EXIT_MS = 240;

/**
 * The place for a side panel. It slides the panel in when `open` becomes true.
 * When `open` becomes false, it keeps the last content on the screen while the panel slides out,
 * then removes it. From 1280px the slot also opens and closes its width, so the list moves smoothly.
 */
export function PanelSlot({
  open,
  width = 420,
  children,
}: {
  open: boolean;
  width?: number;
  children: ReactNode;
}) {
  const [present, setPresent] = useState(open);
  const [kept, setKept] = useState<ReactNode>(children);

  // Adjust state during render (React docs pattern), so the panel shows on the first frame.
  if (open && !present) setPresent(true);
  if (open && children !== kept) setKept(children);

  useEffect(() => {
    if (open || !present) return;
    const t = window.setTimeout(() => setPresent(false), EXIT_MS);
    return () => window.clearTimeout(t);
  }, [open, present]);

  if (!present) return null;
  return (
    <div
      className="panel-slot"
      data-state={open ? "open" : "closed"}
      style={{ "--panel-w": `${width}px` } as CSSProperties}
    >
      {open ? children : kept}
    </div>
  );
}
