"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import dynamic from "next/dynamic";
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
  QrCode,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { Button, RiskBadge, clasesBoton } from "@/components/ui";
import { ComparadorAntesDespues } from "@/components/ComparadorAntesDespues";
import { ModalQrTicket } from "@/components/ModalQrTicket";
import {
  PASOS_SEGUIMIENTO,
  ETIQUETA_ESTADO,
  type TicketPublico,
  type EstadoTicket,
} from "@/contracts/typescript/contrato";
import { estadoVerificacion, type EstadoVerificacion } from "@/lib/verificacion";

const MapaUbicacion = dynamic(() => import("@/components/MapaUbicacion"), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-slate-100" />,
});

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const WHATSAPP_NUMBER = process.env.NEXT_PUBLIC_WHATSAPP_NUMBER ?? "";
const WHATSAPP_TEXTO =
  process.env.NEXT_PUBLIC_WHATSAPP_TEXTO ??
  "Hola GuardaRed, quiero reportar una rama cerca del tendido eléctrico.";

type EstadoCarga = "cargando" | "ok" | "no_encontrado" | "error";

/** Qué pasa ahora con el reporte, en palabras del vecino. */
function textoQueSigue(
  estado: EstadoTicket,
  verificacion: EstadoVerificacion
): string {
  switch (estado) {
    case "recibido":
      return "Estamos revisando tu video para estimar el riesgo. Suele tardar unos minutos.";
    case "analizado":
      return "La municipalidad está revisando el riesgo para decidir el envío de una cuadrilla de poda.";
    case "aprobado":
      return "La municipalidad aprobó el despacho. Estamos coordinando con la empresa de poda.";
    case "despachado":
      if (verificacion === "en_verificacion")
        return "La cuadrilla subió la foto del trabajo terminado. Estamos verificando que el despeje quedó bien.";
      if (verificacion === "rechazada")
        return "La foto del trabajo no confirmó el despeje. La cuadrilla debe volver a revisar el lugar.";
      return "Una cuadrilla va en camino o está trabajando en el lugar.";
    case "cerrado":
      return "El despeje fue verificado con fotografía. Gracias por avisar.";
    case "descartado":
      return "No pudimos confirmar el riesgo con el video enviado.";
  }
}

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
  const params = useParams<{ id: string }>();
  const rawId = Array.isArray(params?.id) ? params.id[0] : params?.id ?? "";
  return (
    <>
      {/^\d+$/.test(rawId) && <title>{`Ticket #${rawId} · GuardaRed`}</title>}
      <SeguimientoTicket rawId={rawId} />
    </>
  );
}

function SeguimientoTicket({ rawId }: { rawId: string }) {
  const router = useRouter();
  const ticketId = Number(rawId);
  const [otroTicketId, setOtroTicketId] = useState("");
  const [fotoError, setFotoError] = useState(false);
  const [mostrarQrModal, setMostrarQrModal] = useState(false);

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
          className="flex flex-1 items-center justify-center px-5 text-sm text-slate-600"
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
            <ShieldAlert className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-xl font-bold text-slate-900">
            No encontramos el ticket #{rawId}
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Verifica el número que recibiste en el mensaje de WhatsApp o envía
            un nuevo reporte si el riesgo persiste.
          </p>
          <Link href="/" className={clasesBoton("primary", "mt-6 px-6")}>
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
            <WifiOff className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-xl font-bold text-slate-900">
            No pudimos consultar el estado ahora
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            El servicio de seguimiento no respondió en este momento. Intenta
            nuevamente en unos segundos.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Button
              onClick={() => {
                setEstadoCarga("cargando");
                setReintento((n) => n + 1);
              }}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Reintentar
            </Button>
            <Link href="/" className={clasesBoton("secondary")}>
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
  const whatsappHref = construirUrlWhatsapp();
  const verificacion = estadoVerificacion(ticket);
  const puntosGanados = ticket.puntos_otorgados ?? 0;
  const descripcionLugar =
    ticket.direccion ??
    `Coordenadas ${ticket.lat.toFixed(4)}, ${ticket.lng.toFixed(4)}`;

  return (
    <div className="min-h-screen flex flex-col bg-background text-ink">
      <Navbar />

      <main className="mx-auto w-full max-w-2xl flex-1 space-y-5 px-5 py-8">
        {avisoConexion && (
          <div
            role="status"
            className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-1 text-sm text-amber-900"
          >
            <span>
              Sin conexión momentánea. Mostrando la última actualización
              recibida.
            </span>
            <button
              type="button"
              onClick={() => setReintento((n) => n + 1)}
              className="inline-flex min-h-11 items-center px-2 font-semibold underline hover:text-amber-950"
            >
              Reintentar
            </button>
          </div>
        )}

        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
          <div className="p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-medium text-slate-600">
                Seguimiento de tu reporte
              </p>
              <h1 className="mt-0.5 text-2xl font-bold text-slate-900">
                Ticket #{ticket.id}
              </h1>
            </div>

            <div className="flex items-center gap-2">
              {ticket.riesgo && !esDescartado && (
                <RiskBadge nivel={ticket.riesgo} className="px-3 py-1 text-xs" />
              )}
              <button
                type="button"
                onClick={() => setMostrarQrModal(true)}
                aria-label={`Mostrar código QR del ticket #${ticket.id}`}
                className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-line-strong bg-white px-3 text-xs font-semibold text-slate-800 transition hover:bg-slate-50"
              >
                <QrCode className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
                QR
              </button>
            </div>
          </div>

          <div
            role="status"
            className={`mt-4 rounded-xl px-4 py-3 text-sm ${
              ticket.estado === "cerrado"
                ? "bg-emerald-50 text-emerald-900"
                : verificacion === "rechazada" || esDescartado
                  ? "bg-warning-soft text-amber-950"
                  : "bg-blue-50 text-slate-800"
            }`}
          >
            <p className="font-semibold">{ETIQUETA_ESTADO[ticket.estado]}</p>
            <p className="mt-0.5">{textoQueSigue(ticket.estado, verificacion)}</p>
          </div>

          <p className="mt-4 flex items-center gap-1.5 text-sm text-slate-700">
            <MapPin className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
            {descripcionLugar}
          </p>

          <p className="mt-1.5 text-xs text-slate-600">
            Reportado el {formatearFechaSantiago(ticket.created_at)}
          </p>
          </div>

          <div className="h-48 border-y border-slate-200 sm:h-56">
            <MapaUbicacion
              lat={ticket.lat}
              lng={ticket.lng}
              riesgo={esDescartado ? null : ticket.riesgo}
              descripcion={descripcionLugar}
            />
          </div>

          <div className="px-6 pb-6">

          <form
            onSubmit={(e) => {
              e.preventDefault();
              const limpio = otroTicketId.trim().replace(/^#/, "");
              if (/^\d+$/.test(limpio)) {
                setOtroTicketId("");
                router.push(`/ticket/${limpio}`);
              }
            }}
            className="mt-4 flex flex-wrap items-center gap-2"
          >
            <label htmlFor="buscar-otro-ticket" className="text-sm font-medium text-slate-700">
              Consultar otro ticket:
            </label>
            <input
              id="buscar-otro-ticket"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              value={otroTicketId}
              onChange={(e) => setOtroTicketId(e.target.value)}
              placeholder="Ej. 4092"
              className="min-h-11 w-28 rounded-xl border border-line-strong px-3 text-sm text-slate-900 placeholder:text-slate-500 focus:border-brand"
            />
            <Button type="submit" variant="secondary">
              Ir a ticket
            </Button>
          </form>
          </div>
        </section>

        {(ticket.foto_antes_url || ticket.foto_despues_url) && (
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-4">
            <h2 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Camera className="h-4 w-4 text-brand" aria-hidden="true" />
              Evidencia fotográfica
            </h2>

            {ticket.foto_antes_url && ticket.foto_despues_url ? (
              <ComparadorAntesDespues
                key={ticket.id}
                ticketId={ticket.id}
                fotoAntesUrl={ticket.foto_antes_url}
                fotoDespuesUrl={ticket.foto_despues_url}
                estadoVerificacion={verificacion}
                confianzaVerificacion={ticket.verificacion?.confianza ?? null}
                alturaClase="h-64 sm:h-80"
              />
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {ticket.foto_antes_url && (
                  <div className="space-y-1.5 sm:col-span-2">
                    <span className="text-xs font-semibold text-slate-600">
                      Antes de la poda
                    </span>
                    <div className="flex h-48 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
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
                        <p className="px-3 text-center text-xs text-slate-600">
                          Imagen de evidencia no disponible.
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {ticket.foto_despues_url && (
                  <div className="space-y-1.5 sm:col-span-2">
                    <span
                      className={`text-xs font-semibold ${
                        verificacion === "verificada"
                          ? "text-emerald-800"
                          : verificacion === "rechazada"
                            ? "text-amber-800"
                            : "text-slate-700"
                      }`}
                    >
                      Después de la poda
                      {verificacion === "en_verificacion" && " · en verificación"}
                      {verificacion === "rechazada" && " · no confirmó el despeje"}
                      {verificacion === "verificada" && " · verificado"}
                    </span>
                    <div className="h-48 overflow-hidden rounded-xl border border-emerald-200 bg-slate-100">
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
            )}
          </section>
        )}

        {ticket.estado === "cerrado" && ticket.oficio_url && (
          <section className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-6 shadow-2xs space-y-3">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                <FileText className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className="space-y-1">
                <h2 className="text-sm font-bold text-emerald-950">
                  Oficio de respaldo disponible
                </h2>
                <p className="text-sm text-emerald-800">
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
              <Download className="h-4 w-4" aria-hidden="true" />
              Descargar oficio (PDF)
            </a>
          </section>
        )}

        {esDescartado ? (
          <section className="rounded-2xl border border-amber-200 bg-amber-50 p-6 space-y-4">
            <div className="flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 shrink-0 text-amber-700 mt-0.5" aria-hidden="true" />
              <div className="space-y-2">
                <h2 className="text-base font-bold text-amber-950">
                  Reporte descartado por validación automática
                </h2>
                <p className="text-sm leading-relaxed text-amber-900">
                  No logramos identificar con claridad vegetación cercana a un
                  tendido eléctrico en el video enviado, o el archivo no pudo
                  procesarse.
                </p>
                <p className="text-sm font-medium text-amber-950">
                  Si el riesgo sigue presente, vuelve a enviarnos un video
                  donde se vean juntos los cables y las ramas desde WhatsApp.
                </p>
              </div>
            </div>

            <ol className="space-y-2.5 border-t border-amber-200/80 pt-3.5 text-sm">
              <li className="flex flex-wrap items-center justify-between gap-x-3 text-amber-900">
                <span className="font-semibold">1. Reporte recibido</span>
                <span>{formatearFechaSantiago(ticket.created_at)}</span>
              </li>
              <li className="flex flex-wrap items-center justify-between gap-x-3 text-amber-950">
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
                  className={clasesBoton("whatsapp", "px-5")}
                >
                  Enviar nuevo reporte por WhatsApp
                </a>
              ) : (
                <Link href="/" className={clasesBoton("primary", "px-5")}>
                  Volver al inicio
                </Link>
              )}
            </div>
          </section>
        ) : (
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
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
                          aria-hidden="true"
                          className={`h-5 w-5 ${
                            esActual ? "text-brand" : "text-emerald-600"
                          }`}
                        />
                      ) : (
                        <Clock className="h-5 w-5 text-slate-500" aria-hidden="true" />
                      )}
                    </div>
                    <div className="flex-1">
                      <p
                        className={`text-sm font-semibold ${
                          completado ? "text-slate-900" : "text-slate-600"
                        }`}
                      >
                        {ETIQUETA_ESTADO[paso]}
                        {!completado && <span className="sr-only"> (pendiente)</span>}
                      </p>
                      {esActual && (
                        <p className="mt-0.5 text-xs text-slate-600">
                          Actualizado el{" "}
                          {formatearFechaSantiago(ticket.updated_at)}
                        </p>
                      )}
                      {paso === "despachado" &&
                        ticket.estado === "despachado" &&
                        verificacion !== "sin_foto" && (
                          <p
                            className={`mt-1 text-xs font-medium ${
                              verificacion === "rechazada"
                                ? "text-amber-800"
                                : "text-slate-700"
                            }`}
                          >
                            {verificacion === "rechazada"
                              ? "La foto del trabajo no confirmó el despeje; se pidió otra."
                              : "Foto del trabajo recibida, en verificación."}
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
                className="inline-flex min-h-11 items-center text-sm font-semibold text-green-800 hover:underline"
              >
                Ver cómo se suman los puntos
              </Link>
            </div>
          </section>
        )}

        <p className="text-center text-xs text-slate-600">
          Privacidad protegida: esta página nunca muestra tu número de teléfono
          ni datos personales.
        </p>
      </main>

      <ModalQrTicket
        abierto={mostrarQrModal}
        onCerrar={() => setMostrarQrModal(false)}
        ticket={ticket}
      />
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
          className="min-h-screen flex items-center justify-center bg-background text-sm text-slate-600"
        >
          Cargando seguimiento del ticket...
        </div>
      }
    >
      <SeguimientoTicketContenido />
    </Suspense>
  );
}
