import type { Metadata } from "next";

export const metadata: Metadata = { title: "Órdenes de cuadrilla" };

export default function CuadrillaLayout({ children }: { children: React.ReactNode }) {
  return children;
}
