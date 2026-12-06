import Link from "next/link";
import type { Metadata } from "next";
import { Compass } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { clasesBoton } from "@/components/ui";

export const metadata: Metadata = { title: "Página no encontrada" };

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <Navbar />
      <main className="mx-auto flex w-full max-w-lg flex-1 flex-col items-center justify-center px-5 py-12 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-700">
          <Compass className="h-6 w-6" aria-hidden="true" />
        </div>
        <h1 className="mt-4 text-xl font-bold text-slate-900">
          No encontramos esta página
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Puede que el enlace esté incompleto. Desde el inicio puedes reportar
          un riesgo o revisar tu ticket.
        </p>
        <Link href="/" className={clasesBoton("primary", "mt-6 px-6")}>
          Ir al inicio
        </Link>
      </main>
    </div>
  );
}
