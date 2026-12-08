"use client";

import { useState } from "react";

/**
 * One Idempotency-Key for each form. It is made when the form opens and kept across retries,
 * so a second tap on "Save" after a slow network cannot make a second document.
 * Call `renew()` after the document is made, if the same form instance can make another one.
 */
export function useIdempotencyKey() {
  const [key, setKey] = useState(() => crypto.randomUUID());
  return { key, renew: () => setKey(crypto.randomUUID()) };
}
