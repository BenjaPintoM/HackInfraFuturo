import type { Metadata } from "next";

export const metadata: Metadata = { title: "Panel municipal" };

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
