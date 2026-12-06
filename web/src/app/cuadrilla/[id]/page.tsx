import React, { Suspense } from "react";
import VistaCuadrillaPage from "@/app/cuadrilla/page";

export default function CuadrillaOrdenDirectaPage() {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-live="polite"
          className="min-h-screen flex items-center justify-center bg-surface-muted text-xs text-slate-500"
        >
          Cargando orden de cuadrilla...
        </div>
      }
    >
      <VistaCuadrillaPage />
    </Suspense>
  );
}
