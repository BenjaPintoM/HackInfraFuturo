import Link from "next/link";
import { ArrowLeft, MessageSquare } from "lucide-react";
import Callout from "@/components/gamificacion/Callout";
import {
  DIAS_CO_REPORTE,
  DISTANCIA_CO_REPORTE_M,
  INSIGNIAS,
  LIMITE_DIARIO,
  NIVELES,
  PUNTOS,
  formatearPuntos,
} from "@/lib/gamificacion";

export const metadata = {
  title: "Cómo se suman puntos · GuardaRed",
};

const FILAS_PUNTOS: ReadonlyArray<{ etiqueta: string; puntos: number; destacada?: boolean }> = [
  { etiqueta: "Aceptado por IA", puntos: PUNTOS.aceptado },
  { etiqueta: "Bono de riesgo medio", puntos: PUNTOS.bonoMedio },
  { etiqueta: "Bono de riesgo crítico", puntos: PUNTOS.bonoCritico },
  { etiqueta: "Poda verificada", puntos: PUNTOS.podaVerificada, destacada: true },
  { etiqueta: "Co-reporte validado", puntos: PUNTOS.coReporte },
  { etiqueta: "Descartado, spam o reenvío", puntos: PUNTOS.descartado },
];

function enlaceWhatsApp(): string | null {
  const numero = (process.env.NEXT_PUBLIC_WHATSAPP_NUMBER ?? "").replace(/\D/g, "");
  if (!numero) return null;
  const texto = process.env.NEXT_PUBLIC_WHATSAPP_TEXTO ?? "";
  return texto
    ? `https://wa.me/${numero}?text=${encodeURIComponent(texto)}`
    : `https://wa.me/${numero}`;
}

export default function RecompensasPage() {
  const whatsapp = enlaceWhatsApp();

  return (
    <main className="mx-auto w-full max-w-xl space-y-4 px-5 py-6">
      <Link
        href="/"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-slate-600 hover:text-ink"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Volver
      </Link>

      <header>
        <p className="text-xs font-bold uppercase tracking-wide text-brand">
          Participación vecinal
        </p>
        <h1 className="mt-1 text-3xl font-extrabold text-ink">Cómo se suman puntos</h1>
        <p className="mt-2 text-sm text-slate-600">
          Los buenos reportes valen más que enviar muchos.
        </p>
      </header>

      <Callout variant="green" titulo="Para que tu reporte ayude">
        <p>
          Desde un lugar seguro, envía un video claro y comparte la ubicación exacta por
          WhatsApp. No te acerques a cables ni ramas.
        </p>
      </Callout>

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-bold text-ink">Puntos por aporte</h2>
        <ul className="mt-3 space-y-1.5">
          {FILAS_PUNTOS.map((fila, i) => (
            <li
              key={fila.etiqueta}
              className={`flex items-center justify-between rounded-md px-3 py-2 text-sm ${
                fila.destacada
                  ? "bg-green-100"
                  : i % 2 === 0
                    ? "bg-slate-50"
                    : "bg-white"
              }`}
            >
              <span className="text-ink">{fila.etiqueta}</span>
              <span className="font-bold text-slate-700">
                {formatearPuntos(fila.puntos, true)}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <Callout variant="blue" titulo="Validación antes de puntuar">
        <p>
          Máximo {LIMITE_DIARIO} reportes con puntos al día por número de WhatsApp. Un
          reintento no vuelve a sumar.
        </p>
        <p className="text-xs">
          Co-reporte: a menos de {DISTANCIA_CO_REPORTE_M} m de un ticket abierto de menos de{" "}
          {DIAS_CO_REPORTE} días. Solo +{PUNTOS.coReporte} pts si se valida; sin bono de
          riesgo.
        </p>
      </Callout>

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-bold text-ink">Niveles</h2>
        <ul className="mt-2 space-y-1.5">
          {NIVELES.map((n) => (
            <li key={n.nombre} className="flex items-center justify-between text-sm">
              <span className="text-ink">{n.nombre}</span>
              <span className="font-bold text-brand">{formatearPuntos(n.desde)}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-bold text-ink">Insignias por impacto</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">
          {INSIGNIAS.map((i) => i.descripcion).join(", ")}.
        </p>
      </section>

      {whatsapp && (
        <a
          href={whatsapp}
          target="_blank"
          rel="noopener noreferrer"
          className="flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-green-100 px-4 py-3 text-sm font-bold text-green-900 transition hover:bg-green-200"
        >
          <MessageSquare className="h-4 w-4" aria-hidden="true" />
          Volver a WhatsApp
        </a>
      )}
      <p className="text-xs text-slate-500">No se publican números de teléfono.</p>
    </main>
  );
}
