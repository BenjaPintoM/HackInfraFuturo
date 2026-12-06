import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: {
    default: "GuardaRed · Avisa de ramas sobre los cables",
    template: "%s · GuardaRed",
  },
  description: "Del primer reporte en terreno a la poda verificada.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es">
      <body className={`${inter.className} min-h-screen bg-background text-ink antialiased`}>
        {children}
      </body>
    </html>
  );
}