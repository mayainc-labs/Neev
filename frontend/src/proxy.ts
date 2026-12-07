import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";
import { NextResponse } from "next/server";

import { DESIGN_PREVIEW } from "@/lib/design-preview";

// Every page needs a signed-in user, except the sign-in page.
const isPublicRoute = createRouteMatcher(["/sign-in(.*)"]);

const protect = clerkMiddleware(async (auth, request) => {
  if (!isPublicRoute(request)) {
    await auth.protect();
  }
});

// Design preview skips Clerk fully (see lib/design-preview.ts).
export default DESIGN_PREVIEW ? () => NextResponse.next() : protect;

export const config = {
  matcher: [
    // Skip Next.js internals and static files.
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
  ],
};
