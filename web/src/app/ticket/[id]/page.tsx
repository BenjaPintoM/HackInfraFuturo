"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  MapPin,
  ShieldAlert,
  Camera,
  RefreshCw,
  WifiOff,
  Download,
  FileText,
  Star,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import {
  PASOS_SEGUIMIENTO,
  ETIQUETA_ESTADO,
  type TicketPublico,
  type EstadoTicket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const WHATSAPP_NUMBER = process.env.NEXT_PUBLIC_WHATSAPP_NUMBER ?? "";
const WHATSAPP_TEXTO =
  process.env.NEXT_PUBLIC_WHATSAPP_TEXTO ??
  "Hola GuardaRed, quiero reportar una rama cerca del tendido eléctrico.";

type EstadoCarga = "cargando" | "ok" | "no_encontrado" | "error";

const ETIQUETA_RIESGO: Record<NivelRiesgo, { texto: string; clase: string }> = {
  critico: { texto: "Riesgo crítico", clase: "bg-riesgo-critico text-white" },
  medio: { texto: "Riesgo medio", clase: "bg-riesgo-medio text-slate-950" },
  bajo: { texto: "Riesgo bajo", clase: "bg-riesgo-bajo text-white" },
};

function formatearFechaSantiago(iso: string): string {
  return new Date(iso).toLocaleString("es-CL", {
    timeZone: "America/Santiago",
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function construirUrlWhatsapp(): string | null {
  const limpio = WHATSAPP_NUMBER.replace(/\D/g, "");
  if (!limpio) return null;
  return `https://wa.me/${limpio}?text=${encodeURIComponent(WHATSAPP_TEXTO)}`;
}

function SeguimientoTicketContenido() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const rawId = Array.isArray(params?.id) ? params.id[0] : params?.id ?? "";
  const ticketId = Number(rawId);
  const [otroTicketId, setOtroTicketId] = useState("");
  const [fotoError, setFotoError] = useState(false);

  const [ticket, setTicket] = useState<TicketPublico | null>(null);
  const [estadoCarga, setEstadoCarga] = useState<EstadoCarga>("cargando");
  const [avisoConexion, setAvisoConexion] = useState(false);
  const [reintento, setReintento] = useState(0);

  const consultarTicket = useCallback(
    async (signal?: AbortSignal) => {
      if (!Number.isInteger(ticketId) || ticketId <= 0) {
        setEstadoCarga("no_encontrado");
        return;
      }

      try {
        const res = await fetch(`${API_URL}/api/tickets/${ticketId}/publico`, {
          signal,
          cache: "no-store",
        });
        if (res.status === 404) {
          setEstadoCarga("no_encontrado");
          return;
        }
        if (!res.ok) {
          setEstadoCarga((prev) => (prev === "ok" ? "ok" : "error"));
          setAvisoConexion(true);
          return;
        }
        const data = (await res.json()) as TicketPublico;
        setTicket(data);
        setAvisoConexion(false);
        setEstadoCarga("ok");
      } catch {
        if (!signal?.aborted) {
          setEstadoCarga((prev) => (prev === "ok" ? "ok" : "error"));
          setAvisoConexion(true);
        }
      }
    },
    [ticketId]
  );

  useEffect(() => {
    const ctrl = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void consultarTicket(ctrl.signal);
    const intervalo = setInterval(() => {
      void consultarTicket(ctrl.signal);
    }, 15_000);

    return () => {
      ctrl.abort();
      clearInterval(intervalo);
    };
  }, [consultarTicket, reintento]);

  if (estadoCarga === "cargando") {
    return (
      <div className="min-h-screen flex flex-col bg-background">
        <Navbar />
        <main
          role="status"
          aria-live="polite"
          className="flex flex-1 items-center justify-center px-5 text-sm text-slate-500"
        >
          Consultando estado del ticket #{rawId}...
        </main>
      </div>
    );
  }

  if (estadoCarga === "no_encontrado") {
    return (
      <div className="min-h-screen flex flex-col bg-background">
        <Navbar />
        <main className="mx-auto flex w-full max-w-lg flex-1 flex-col items-center justify-center px-5 py-12 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-100 text-riesgo-critico">
            <ShieldAlert className="h-6 w-6" />
          </div>
          <h1 className="mt-4 text-xl font-bold text-slate-900">
            No encontramos el ticket #{rawId}
          </h1>
          <p className="mt-2 text-sm text-slate-500">
            Verifica el número que recibiste en el mensaje de WhatsApp o envía
            un nuevo reporte si el riesgo persiste.
          </p>
          <Link
            href="/"
            className="mt-6 rounded-xl bg-brand px-6 py-3 text-sm font-semibold text-white transition hover:bg-brand-hover"
          >
            Buscar otro ticket
          </Link>
        </main>
      </div>
    );
  }

  if (estadoCarga === "error" || !ticket) {
    return (
      <div className="min-h-screen flex flex-col bg-background">
        <Navbar />
        <main className="mx-auto flex w-full max-w-lg flex-1 flex-col items-center justify-center px-5 py-12 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-700">
            <WifiOff className="h-6 w-6" />
          </div>
          <h1 className="mt-4 text-xl font-bold text-slate-900">
            No pudimos consultar el estado ahora
          </h1>
          <p className="mt-2 text-sm text-slate-500">
            El servicio de seguimiento no respondió en este momento. Intenta
            nuevamente en unos segundos.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => {
                setEstadoCarga("cargando");
                setReintento((n) => n + 1);
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-brand px-5 py-3 text-sm font-semibold text-white transition hover:bg-brand-hover"
            >
              <RefreshCw className="h-4 w-4" />
              Reintentar
            </button>
            <Link
              href="/"
              className="rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
            >
              Volver al inicio
            </Link>
          </div>
        </main>
      </div>
    );
  }

  const esDescartado = ticket.estado === "descartado";
  const indicePasoActual = PASOS_SEGUIMIENTO.indexOf(
    ticket.estado as (typeof PASOS_SEGUIMIENTO)[number]
  );
  const badgeRiesgo = ticket.riesgo ? ETIQUETA_RIESGO[ticket.riesgo] : null;
  // TODO(#61): quitar la extensión cuando TicketPublico incluya puntos_otorgados.
  const puntosGanados =
    (ticket as TicketPublico & { puntos_otorgados?: number | null }).puntos_otorgados ?? 0;
  const whatsappHref = construirUrlWhatsapp();

  return (
    <div className="min-h-screen flex flex-col bg-background text-ink">
      <Navbar />

      <main className="mx-auto w-full max-w-2xl flex-1 space-y-5 px-5 py-8">
        {avisoConexion && (
          <div
            role="status"
            className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900"
          >
            <span>
              Sin conexión momentánea. Mostrando la última actualización
              recibida.
            </span>
            <button
              type="button"
              onClick={() => setReintento((n) => n + 1)}
              className="font-semibold underline hover:text-amber-950"
            >
              Reintentar
            </button>
          </div>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold tracking-wider text-brand uppercase">
                SEGUIMIENTO CIUDADANO
              </p>
              <h1 className="mt-0.5 text-2xl font-bold text-slate-900">
                Ticket #{ticket.id}
              </h1>
            </div>

            {badgeRiesgo && !esDescartado && (
              <span
                className={`${badgeRiesgo.clase} rounded-full px-3 py-1 text-xs font-bold`}
              >
                {badgeRiesgo.texto}
              </span>
            )}
          </div>

          <p className="mt-3 flex items-center gap-1.5 text-xs text-slate-600">
            <MapPin className="h-4 w-4 shrink-0 text-slate-400" />
            {ticket.direccion ??
              `Coordenadas ${ticket.lat.toFixed(4)}, ${ticket.lng.toFixed(4)}`}
          </p>

          <p className="mt-1.5 text-[11px] text-slate-400">
            Reportado el {formatearFechaSantiago(ticket.created_at)}
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              const limpio = otroTicketId.trim().replace(/^#/, "");
              if (/^\d+$/.test(limpio)) {
                setOtroTicketId("");
                router.push(`/ticket/${limpio}`);
              }
            }}
            className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3.5"
          >
            <label htmlFor="buscar-otro-ticket" className="text-xs font-medium text-slate-500">
              Consultar otro ticket:
            </label>
            <input
              id="buscar-otro-ticket"
              type="text"
              inputMode="numeric"
              value={otroTicketId}
              onChange={(e) => setOtroTicketId(e.target.value)}
              placeholder="Ej. 4092"
              className="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900 focus:border-brand focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-200"
            >
              Ir a ticket
            </button>
          </form>
        </section>

        {esDescartado ? (
          <section className="rounded-2xl border border-amber-200 bg-amber-50 p-6 space-y-4">
            <div className="flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 shrink-0 text-amber-600 mt-0.5" />
              <div className="space-y-2">
                <h2 className="text-base font-bold text-amber-950">
                  Reporte descartado por validación automática
                </h2>
                <p className="text-xs leading-relaxed text-amber-900">
                  No logramos identificar con claridad vegetación cercana a un
                  tendido eléctrico en el video enviado, o el archivo no pudo
                  procesarse.
                </p>
                <p className="text-xs font-medium text-amber-950">
                  Si el riesgo sigue presente, vuelve a enviarnos un video
                  donde se vean juntos los cables y las ramas desde WhatsApp.
                </p>
              </div>
            </div>

            <ol className="space-y-2.5 border-t border-amber-200/80 pt-3.5 text-xs">
              <li className="flex items-center justify-between text-amber-900">
                <span className="font-semibold">1. Reporte recibido</span>
                <span>{formatearFechaSantiago(ticket.created_at)}</span>
              </li>
              <li className="flex items-center justify-between text-amber-950">
                <span className="font-semibold">
                  2. {ETIQUETA_ESTADO.descartado}
                </span>
                <span>{formatearFechaSantiago(ticket.updated_at)}</span>
              </li>
            </ol>

            <div className="pt-1">
              {whatsappHref ? (
                <a
                  href={whatsappHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-block rounded-xl bg-whatsapp px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-whatsapp-hover"
                >
                  Enviar nuevo reporte por WhatsApp
                </a>
              ) : (
                <Link
                  href="/"
                  className="inline-block rounded-xl bg-brand px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-brand-hover"
                >
                  Volver al inicio
                </Link>
              )}
            </div>
          </section>
        ) : (
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <h2 className="text-sm font-bold text-slate-900">
              Estado del reporte
            </h2>

            <ol className="mt-5 space-y-4">
              {PASOS_SEGUIMIENTO.map((paso: EstadoTicket, idx: number) => {
                const completado = idx <= indicePasoActual;
                const esActual = idx === indicePasoActual;

                return (
                  <li
                    key={paso}
                    aria-current={esActual ? "step" : undefined}
                    className="flex items-start gap-3.5"
                  >
                    <div className="mt-0.5">
                      {completado ? (
                        <CheckCircle2
                          className={`h-5 w-5 ${
                            esActual ? "text-brand" : "text-emerald-600"
                          }`}
                        />
                      ) : (
                        <Clock className="h-5 w-5 text-slate-300" />
                      )}
                    </div>
                    <div className="flex-1">
                      <p
                        className={`text-sm font-semibold ${
                          completado ? "text-slate-900" : "text-slate-400"
                        }`}
                      >
                        {ETIQUETA_ESTADO[paso]}
                      </p>
                      {esActual && (
                        <p className="mt-0.5 text-xs text-slate-500">
                          Actualizado el{" "}
                          {formatearFechaSantiago(ticket.updated_at)}
                        </p>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>
        )}

        {puntosGanados > 0 && (
          <section className="flex items-center gap-3 rounded-2xl border border-green-200 bg-green-50 p-5">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-green-100 text-green-800">
              <Star className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-sm font-bold text-green-900">
                Este reporte sumó {puntosGanados} {puntosGanados === 1 ? "punto" : "puntos"}
              </p>
              <Link
                href="/recompensas"
                className="text-xs font-semibold text-green-800 hover:underline"
              >
                Ver cómo se suman los puntos
              </Link>
            </div>
          </section>
        )}

        {ticket.estado === "cerrado" && ticket.oficio_url && (
          <section className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-6 shadow-xs space-y-3">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                <FileText className="h-4 w-4" />
              </div>
              <div className="space-y-1">
                <h2 className="text-sm font-bold text-emerald-950">
                  Oficio de respaldo disponible
                </h2>
                <p className="text-xs text-emerald-800">
                  El despeje fue verificado y documentado oficialmente. Puedes
                  descargar el informe sin datos personales.
                </p>
              </div>
            </div>
            <a
              href={ticket.oficio_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 py-3 text-sm font-semibold text-white transition hover:bg-emerald-800 sm:w-auto"
            >
              <Download className="h-4 w-4" />
              Descargar oficio (PDF)
            </a>
          </section>
        )}

        {(ticket.foto_antes_url || ticket.foto_despues_url) && (
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <h2 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Camera className="h-4 w-4 text-brand" />
              Evidencia fotográfica
            </h2>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {ticket.foto_antes_url && (
                <div className="space-y-1.5">
                  <span className="text-[11px] font-semibold text-slate-500 uppercase">
                    Antes de la intervención
                  </span>
                  <div className="flex h-44 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                    {!fotoError ? (
                      <>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={ticket.foto_antes_url}
                          alt={`Fotografía inicial del reporte #${ticket.id} antes de la intervención`}
                          className="h-full w-full object-cover"
                          onError={() => setFotoError(true)}
                        />
                      </>
                    ) : (
                      <p className="px-3 text-center text-xs text-slate-500">
                        Imagen de evidencia no disponible.
                      </p>
                    )}
                  </div>
                </div>
              )}

              {ticket.foto_despues_url && (
                <div className="space-y-1.5">
                  <span className="text-[11px] font-semibold text-emerald-700 uppercase">
                    Después de la poda
                  </span>
                  <div className="h-44 overflow-hidden rounded-xl border border-emerald-200 bg-slate-100">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={ticket.foto_despues_url}
                      alt={`Fotografía posterior del reporte #${ticket.id} tras la poda`}
                      className="h-full w-full object-cover"
                    />
                  </div>
                </div>
              )}
            </div>
          </section>
        )}

        <p className="text-center text-[11px] text-slate-400">
          Privacidad protegida: esta página nunca muestra tu número de teléfono
          ni datos personales.
        </p>
      </main>
    </div>
  );
}

export default function SeguimientoTicketPage() {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-live="polite"
          className="min-h-screen flex items-center justify-center bg-background text-sm text-slate-500"
        >
          Cargando seguimiento del ticket...
        </div>
      }
    >
      <SeguimientoTicketContenido />
    </Suspense>
  );
}
