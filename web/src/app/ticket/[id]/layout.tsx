import type { Metadata } from "next";

// Título estático: leer `params` en generateMetadata bloquea el prerender con
// Cache Components. La página cliente lo reemplaza por "Ticket #id" con <title>.
export const metadata: Metadata = { title: "Seguimiento de ticket" };

export default function TicketLayout({ children }: { children: React.ReactNode }) {
  return children;
}
