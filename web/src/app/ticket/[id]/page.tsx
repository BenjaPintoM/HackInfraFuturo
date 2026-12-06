"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  AlertTriangle,
  MapPin,
  ShieldAlert,
  Camera,
} from "lucide-react";
import { supabase } from "@/lib/supabase";
import {
  PASOS_SEGUIMIENTO,
  ETIQUETA_ESTADO,
  COLOR_RIESGO,
  type TicketPublico,
  type EstadoTicket,
} from "@/contracts/typescript/contrato";
import ticketPublicoEjemplo from "@/contracts/ejemplos/ticket_publico.json";
import ticketDescartadoEjemplo from "@/contracts/ejemplos/ticket_descartado.json";

function SeguimientoTicketContenido() {
  const params = useParams<{ id: string }>();
  const rawId = Array.isArray(params?.id) ? params.id[0] : params?.id || "";
  const ticketId = Number(rawId);

  const [ticket, setTicket] = useState<TicketPublico | null>(null);
  const [cargando, setCargando] = useState(true);
  const [noEncontrado, setNoEncontrado] = useState(false);

  useEffect(() => {
    let montado = true;

    async function obtenerTicket() {
      if (!Number.isInteger(ticketId) || ticketId <= 0) {
        if (montado) {
          setNoEncontrado(true);
          setCargando(false);
        }
        return;
      }

      const { data, error } = await supabase
        .from("tickets")
        .select(
          "id, estado, riesgo, direccion, lat, lng, foto_antes_url, foto_despues_url, created_at, updated_at"
        )
        .eq("id", ticketId)
        .maybeSingle();

      if (!montado) return;

      if (!error && data) {
        setTicket(data as TicketPublico);
        setCargando(false);
        return;
      }

      const ejemploValido = ticketPublicoEjemplo as TicketPublico;
      const ejemploDescartado =
        ticketDescartadoEjemplo as unknown as TicketPublico;

      if (ticketId === ejemploValido.id || ticketId === 4092) {
        setTicket({ ...ejemploValido, id: ticketId });
      } else if (ticketId === ejemploDescartado.id || ticketId === 4090) {
        setTicket({
          id: ticketId,
          estado: "descartado",
          riesgo: null,
          direccion: ejemploDescartado.direccion ?? "Ubicación reportada",
          lat: ejemploDescartado.lat,
          lng: ejemploDescartado.lng,
          foto_antes_url: ejemploDescartado.foto_antes_url ?? null,
          foto_despues_url: null,
          created_at: ejemploDescartado.created_at,
          updated_at: ejemploDescartado.updated_at,
        });
      } else {
        setNoEncontrado(true);
      }
      setCargando(false);
    }

    obtenerTicket();

    const channel = supabase
      .channel(`ticket-publico-${ticketId}`)
      .on(
        "postgres_changes",
        {
          event: "UPDATE",
          schema: "public",
          table: "tickets",
          filter: `id=eq.${ticketId}`,
        },
        (payload) => {
          if (!montado) return;
          const actualizado = payload.new as TicketPublico;
          setTicket((prev) =>
            prev
              ? {
                  ...prev,
                  estado: actualizado.estado,
                  riesgo: actualizado.riesgo,
                  direccion: actualizado.direccion,
                  foto_antes_url: actualizado.foto_antes_url,
                  foto_despues_url: actualizado.foto_despues_url,
                  updated_at: actualizado.updated_at,
                }
              : null
          );
        }
      )
      .subscribe();

    return () => {
      montado = false;
      supabase.removeChannel(channel);
    };
  }, [ticketId]);

  if (cargando) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background text-sm text-slate-500">
        Consultando estado del ticket #{rawId}...
      </div>
    );
  }

  if (noEncontrado || !ticket) {
    return (
      <div className="min-h-screen flex flex-col bg-background">
        <header className="bg-navy text-white px-5 py-4">
          <div className="mx-auto flex max-w-2xl items-center justify-between">
            <Link href="/" className="text-base font-bold tracking-tight">
              GuardaRed
            </Link>
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Volver al inicio
            </Link>
          </div>
        </header>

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

  const esDescartado = ticket.estado === "descartado";
  const indicePasoActual = PASOS_SEGUIMIENTO.indexOf(
    ticket.estado as (typeof PASOS_SEGUIMIENTO)[number]
  );

  return (
    <div className="min-h-screen flex flex-col bg-background text-ink">
      <header className="bg-navy text-white px-5 py-4">
        <div className="mx-auto flex max-w-2xl items-center justify-between">
          <Link href="/" className="text-base font-bold tracking-tight">
            GuardaRed
          </Link>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Inicio
          </Link>
        </div>
      </header>

      <main className="mx-auto w-full max-w-2xl flex-1 space-y-5 px-5 py-8">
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

            {ticket.riesgo && !esDescartado && (
              <span
                style={{ backgroundColor: COLOR_RIESGO[ticket.riesgo] }}
                className="rounded-full px-3 py-1 text-xs font-bold text-white uppercase"
              >
                Riesgo {ticket.riesgo}
              </span>
            )}
          </div>

          <p className="mt-3 flex items-center gap-1.5 text-xs text-slate-600">
            <MapPin className="h-4 w-4 shrink-0 text-slate-400" />
            {ticket.direccion ||
              `Coordenadas ${ticket.lat.toFixed(4)}, ${ticket.lng.toFixed(4)}`}
          </p>
        </section>

        {esDescartado ? (
          <section className="rounded-2xl border border-amber-200 bg-amber-50 p-6">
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
                <div className="pt-2">
                  <Link
                    href="/"
                    className="inline-block rounded-xl bg-whatsapp px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-whatsapp-hover"
                  >
                    Enviar nuevo reporte por WhatsApp
                  </Link>
                </div>
              </div>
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
                  <li key={paso} className="flex items-start gap-3.5">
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
                          {new Date(ticket.updated_at).toLocaleString("es-CL")}
                        </p>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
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
                  <div className="h-44 overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={ticket.foto_antes_url}
                      alt="Evidencia inicial"
                      className="h-full w-full object-cover"
                    />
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
                      alt="Evidencia de cierre"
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
        <div className="min-h-screen flex items-center justify-center bg-background text-sm text-slate-500">
          Cargando seguimiento del ticket...
        </div>
      }
    >
      <SeguimientoTicketContenido />
    </Suspense>
  );
}
