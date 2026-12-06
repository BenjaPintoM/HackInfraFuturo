import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "GuardaRed · Prevención inteligente de cortes eléctricos",
  description: "Del primer reporte en terreno a la poda verificada.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es">
      <body className={`${inter.className} min-h-screen bg-[#f8fafc] text-slate-900 antialiased`}>
        {children}
      </body>
    </html>
  );
}