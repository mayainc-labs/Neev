import { SignUp } from "@clerk/nextjs";
import { Suspense } from "react";

import { SignInSkeleton } from "@/components/erp/skeleton";

// Only for a person who opens the link of a Clerk invitation email. Clerk refuses a sign-up without
// an invitation when the Clerk application is in "Restricted" mode.
export default function SignUpPage() {
  return (
    <main className="flex min-h-screen items-center justify-center">
      <Suspense fallback={<SignInSkeleton />}>
        <SignUp />
      </Suspense>
    </main>
  );
}
