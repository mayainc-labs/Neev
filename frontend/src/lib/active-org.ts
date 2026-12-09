/**
 * The organisation that the user works in. The API client sends it as the header X-Org-Id.
 * The backend checks the membership on each request, so this value never gives access by itself.
 */
const KEY = "neev.org";

export function getActiveOrg(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setActiveOrg(id: number | null): void {
  try {
    if (id === null) window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, String(id));
  } catch {
    // Private mode: the user has one organisation for each page load.
  }
}
