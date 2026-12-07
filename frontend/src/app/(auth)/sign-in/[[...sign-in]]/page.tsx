import { SignIn } from "@clerk/nextjs";
import { Suspense } from "react";

// Sign-up is by invitation only. There is no public sign-up page.
// <SignIn> reads the URL at runtime, so it must be inside <Suspense> (Next.js 16 Cache Components).
export default function SignInPage() {
  return (
    <main className="flex min-h-screen items-center justify-center">
      <Suspense fallback={null}>
        <SignIn />
      </Suspense>
    </main>
  );
}
