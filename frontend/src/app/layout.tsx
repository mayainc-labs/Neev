import type { Metadata } from "next";
import { Roboto_Flex, Roboto_Mono } from "next/font/google";
import { ClerkProvider } from "@clerk/nextjs";

import { QueryProvider } from "@/lib/api/query-provider";
import { DESIGN_PREVIEW } from "@/lib/design-preview";
import "./globals.css";

// Self-hosted by next/font. Roboto Flex carries every reading voice; its weight axis carries value.
const flex = Roboto_Flex({ subsets: ["latin"], axes: ["opsz", "wdth"], variable: "--font-flex" });
const mono = Roboto_Mono({ subsets: ["latin"], variable: "--font-roboto-mono" });

export const metadata: Metadata = {
  title: "Neev",
  description: "Neev: purchase, trucks, stock, and approvals for building-material suppliers",
  icons: { icon: { url: "/assets/logo.svg", type: "image/svg+xml" } },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-IN" className={`${flex.variable} ${mono.variable}`}>
      <body>
        {DESIGN_PREVIEW ? (
          <QueryProvider>{children}</QueryProvider>
        ) : (
          <ClerkProvider>
            <QueryProvider>{children}</QueryProvider>
          </ClerkProvider>
        )}
      </body>
    </html>
  );
}
