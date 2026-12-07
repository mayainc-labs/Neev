/**
 * Design preview: open ERP pages without Clerk, for design screenshots.
 * It is on only in `next dev` with DESIGN_PREVIEW=1. A production build always sees false.
 * Read it only in server code (proxy, server layouts).
 */
export const DESIGN_PREVIEW = process.env.NODE_ENV === "development" && process.env.DESIGN_PREVIEW === "1";
