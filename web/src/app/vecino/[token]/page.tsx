import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowRight, Lock, MessageSquare } from "lucide-react";
import FilaHistorial from "@/components/gamificacion/FilaHistorial";
import InsigniaCard from "@/components/gamificacion/InsigniaCard";
import TarjetaNivel from "@/components/gamificacion/TarjetaNivel";
import { INSIGNIAS, type InsigniaCodigo } from "@/lib/gamificacion";
import { esTokenDemo, obtenerPerfil } from "@/lib/vecinos";
import { enlaceWhatsApp } from "@/lib/whatsapp";

// El enlace del perfil es privado (token firmado): que no lo indexen los buscadores.
export const metadata: Metadata = {
  title: "Mi perfil vecinal · GuardaRed",
  robots: { index: false, follow: false },
};

// Perfil privado por token: se renderiza en cada petición, sin shell estático.
export const instant = false;

const ORDEN_INSIGNIAS: ReadonlyArray<InsigniaCodigo> = [
  "primer_reporte",
  "primer_reporte_critico",
  "previsor",
  "podas_logradas",
];

export default async function PerfilVecinoPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  const resultado = await obtenerPerfil(token);

  if (resultado.estado === "no_encontrado") notFound();

  if (resultado.estado === "error") {
    return (
      <main className="mx-auto w-full max-w-xl px-5 py-10">
        <div role="alert" className="rounded-xl border border-slate-200 bg-white p-5">
          <h1 className="text-lg font-bold text-ink">No pudimos cargar tu perfil</h1>
          <p className="mt-2 text-sm text-slate-600">
            Intenta de nuevo en un momento. Si el problema sigue, pide un enlace nuevo
            escribiendo PUNTOS por WhatsApp.
          </p>
          <Link
            href="/"
            className="mt-4 inline-flex min-h-11 items-center text-sm font-semibold text-brand hover:underline"
          >
            Volver al inicio
          </Link>
        </div>
      </main>
    );
  }

  const { perfil } = resultado;
  const filas = ORDEN_INSIGNIAS.map((codigo) => {
    const meta = INSIGNIAS.find((i) => i.codigo === codigo);
    const estado = perfil.insignias.find((i) => i.codigo === codigo);
    return {
      codigo,
      nombre: meta?.nombre ?? codigo,
      desbloqueada: estado?.desbloqueada ?? false,
      detalle: estado?.detalle,
    };
  });
  const conseguidas = filas.filter((f) => f.desbloqueada).length;
  const whatsappAlias = enlaceWhatsApp("ALIAS ");

  return (
    <main className="mx-auto w-full max-w-xl space-y-4 px-5 py-6">
      <header>
        <p className="text-xs font-bold uppercase tracking-wide text-brand">
          Mi aporte{perfil.comuna ? ` / ${perfil.comuna}` : ""}
        </p>
        <h1 className="mt-1 text-3xl font-extrabold text-ink">Mi perfil vecinal</h1>
      </header>

      <TarjetaNivel alias={perfil.alias} puntos={perfil.puntos} />

      <p className="flex items-center gap-2 text-sm text-slate-600">
        <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
        Acceso desde WhatsApp. Tu teléfono no se muestra.
      </p>

      <section>
        <div className="flex items-baseline justify-between">
          <h2 className="text-xl font-bold text-ink">Insignias</h2>
          <p className="text-xs font-bold uppercase text-green-800">
            {conseguidas} de {filas.length} conseguidas
          </p>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3">
          {filas.map((f) => (
            <InsigniaCard
              key={f.codigo}
              codigo={f.codigo}
              nombre={f.nombre}
              desbloqueada={f.desbloqueada}
              detalle={f.detalle}
            />
          ))}
        </div>
      </section>

      <section>
        <h2 className="text-xl font-bold text-ink">Historial de aportes</h2>
        <div className="mt-3 rounded-xl border border-slate-200 bg-white px-4 py-1">
          {perfil.historial.length === 0 ? (
            <p className="py-4 text-sm text-slate-500">Aún no tienes aportes.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {perfil.historial.map((a, i) => (
                <li key={`${a.ticket_id}-${i}`}>
                  <FilaHistorial
                    ticketId={a.ticket_id}
                    descripcion={a.descripcion}
                    puntos={a.puntos}
                  />
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <div className="grid grid-cols-2 gap-3">
        {whatsappAlias ? (
          <a
            href={whatsappAlias}
            target="_blank"
            rel="noopener noreferrer"
            className="flex min-h-11 items-center justify-center gap-2 rounded-lg bg-green-100 px-3 py-3 text-sm font-bold text-green-900 transition hover:bg-green-200"
          >
            <MessageSquare className="h-4 w-4" aria-hidden="true" />
            Alias por WhatsApp
          </a>
        ) : (
          <span />
        )}
        <Link
          href="/recompensas"
          className="flex min-h-11 items-center justify-center gap-2 rounded-lg bg-blue-50 px-3 py-3 text-sm font-bold text-brand transition hover:bg-blue-100"
        >
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
          Cómo sumar
        </Link>
      </div>

      {esTokenDemo(token) && (
        <p className="text-xs text-slate-500">Perfil de demostración · No requiere cuenta</p>
      )}
    </main>
  );
}
