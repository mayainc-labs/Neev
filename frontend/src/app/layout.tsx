import type { Metadata } from "next";
import { ClerkProvider } from "@clerk/nextjs";

import { QueryProvider } from "@/lib/api/query-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "BricksPrime ERP",
  description: "BricksPrime Khushi Pvt Ltd ERP",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <ClerkProvider>
      <html lang="en-IN">
        <body>
          <QueryProvider>{children}</QueryProvider>
        </body>
      </html>
    </ClerkProvider>
  );
}
