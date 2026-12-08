import type { Metadata } from "next";

import { SettingsScreen } from "@/features/settings/settings-screen";

export const metadata: Metadata = { title: "Settings · Neev" };

export default function SettingsPage() {
  return <SettingsScreen />;
}
