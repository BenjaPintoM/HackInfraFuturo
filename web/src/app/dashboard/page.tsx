"use client";

import React, { useEffect, useState, useMemo } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  LayoutGrid,
  ClipboardList,
  FileText,
  ArrowLeftRight,
  Shield,
  Download,
} from "lucide-react";
import { supabase } from "@/lib/supabase";
import { type Ticket } from "@/contracts/typescript/contrato";
import ticketCritico from "@/contracts/ejemplos/ticket_critico.json";
import ticketBajo from "@/contracts/ejemplos/ticket_bajo.json";
import ticketRecibido from "@/contracts/ejemplos/ticket_recibido.json";

const MapaComunal = dynamic(() => import("@/components/MapaComunal"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center rounded-xl bg-slate-100 text-sm text-slate-500">
      Cargando mapa comunal...
    </div>
  ),
});

const TICKETS_INICIALES: Ticket[] = [
  ticketCritico as Ticket,
  ticketBajo as Ticket,
  ticketRecibido as Ticket,
];

export default function DashboardComunalPage() {
  const [tickets, setTickets] = useState<Ticket[]>(TICKETS_INICIALES);
  const [ticketActivo, setTicketActivo] = useState<Ticket | null>(
    TICKETS_INICIALES[0] ?? null
  );
  const [aprobandoId, setAprobandoId] = useState<number | null>(null);
  const [despachoSimuladoOk, setDespachoSimuladoOk] = useState(false);

  useEffect(() => {
    let montado = true;

    async function cargarTickets() {
      const { data, error } = await supabase
        .from("tickets")
        .select("*")
        .order("created_at", { ascending: false });

      if (!error && data && data.length > 0 && montado) {
        setTickets(data as Ticket[]);
        setTicketActivo((data as Ticket[])[0]);
      }
    }

    cargarTickets();

    const channel = supabase
      .channel("dashboard-tickets-realtime")
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "tickets" },
        (payload) => {
          if (!montado) return;
          if (payload.eventType === "INSERT") {
            const nuevo = payload.new as Ticket;
            setTickets((prev) => [nuevo, ...prev]);
            setTicketActivo(nuevo);
          } else if (payload.eventType === "UPDATE") {
            const actualizado = payload.new as Ticket;
            setTickets((prev) =>
              prev.map((t) => (t.id === actualizado.id ? actualizado : t))
            );
          }
        }
      )
      .subscribe();

    return () => {
      montado = false;
      supabase.removeChannel(channel);
    };
  }, []);

  const handleAprobarDespacho = async (ticketId: number) => {
    setAprobandoId(ticketId);
    const ahora = new Date().toISOString();

    setTickets((prev) =>
      prev.map((t) =>
        t.id === ticketId
          ? { ...t, estado: "aprobado", updated_at: ahora }
          : t
      )
    );
    setDespachoSimuladoOk(true);

    const { error } = await supabase
      .from("tickets")
      .update({ estado: "aprobado", updated_at: ahora })
      .eq("id", ticketId);

    if (error) {
      console.warn("Actualizado en modo demostración:", error.message);
    }
    setAprobandoId(null);
  };

  const kpis = useMemo(() => {
    const extraDespachados = despachoSimuladoOk ? 1 : 0;
    return {
      detectados: 128 + Math.max(0, tickets.length - 3),
      despachados: 27 + extraDespachados,
      oficios: 14 + extraDespachados,
      cerrados: 21,
    };
  }, [tickets.length, despachoSimuladoOk]);

  const ticketDestacado = ticketActivo || tickets[0];

  return (
    <div className="min-h-screen flex bg-[#F4F6F9] text-ink">
      <aside className="hidden w-60 shrink-0 flex-col justify-between bg-navy text-white lg:flex">
        <div className="p-5">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-600 bg-slate-800">
              <Shield className="h-4 w-4 text-white" />
            </div>
            <span className="text-base font-bold tracking-tight">
              GuardaRed
            </span>
          </Link>

          <div className="mt-7">
            <p className="text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
              ESPACIO DE TRABAJO
            </p>
            <p className="mt-1 text-sm font-bold text-white">Municipalidad</p>
          </div>

          <div className="mt-7">
            <p className="text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
              MONITOREO
            </p>
            <nav className="mt-2.5 space-y-1 text-xs">
              <div className="flex items-center gap-2.5 rounded-lg bg-brand px-3 py-2.5 font-semibold text-white">
                <LayoutGrid className="h-4 w-4" />
                Vista comunal
              </div>
              <Link
                href="/cuadrilla"
                className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
              >
                <ClipboardList className="h-4 w-4" />
                Órdenes de trabajo
              </Link>
              <Link
                href="/ticket/4092"
                className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
              >
                <FileText className="h-4 w-4" />
                Oficios enviados
              </Link>
              <Link
                href="/"
                className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
              >
                <ArrowLeftRight className="h-4 w-4" />
                Cambiar perfil
              </Link>
            </nav>
          </div>

          <div className="mt-8 rounded-xl border border-slate-800 bg-slate-900/90 p-3.5">
            <p className="text-[10px] font-bold tracking-wider text-amber-400 uppercase">
              ENTORNO DEMO
            </p>
            <p className="mt-1 text-xs text-slate-300">San Joaquín · Chile</p>
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <main className="mx-auto w-full max-w-[1360px] flex-1 space-y-4 p-5 sm:p-7">
          <header className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-[11px] font-bold tracking-wider text-brand uppercase">
                03 / MUNICIPALIDAD
              </p>
              <h1 className="mt-0.5 text-2xl font-bold tracking-tight text-slate-900">
                Dashboard comunal
              </h1>
              <p className="text-xs text-slate-500">
                Dirección de Aseo y Ornato · Central de monitoreo
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50/90 px-4 py-2.5 text-right">
              <p className="text-[11px] font-bold tracking-wide text-emerald-800 uppercase">
                SAN JOAQUÍN · DEMO
              </p>
              <p className="text-[11px] text-emerald-700">
                Aprobación humana antes del despacho
              </p>
            </div>
          </header>

          <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {kpis.detectados}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">
                Puntos críticos detectados
              </p>
            </div>
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {kpis.despachados}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">
                Despachos aprobados
              </p>
            </div>
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {kpis.oficios}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">Oficios enviados</p>
            </div>
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {kpis.cerrados}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">Tickets cerrados</p>
            </div>
          </section>

          <section className="rounded-xl border border-amber-200 bg-[#FEF6E7] px-5 py-3.5">
            <p className="text-xs font-bold text-amber-900">
              Alerta viento 60 km/h — priorizando 19 árboles críticos
            </p>
            <p className="mt-0.5 text-[11px] text-amber-800/80">
              Pronóstico comunal para el jueves · priorización de revisión y
              despacho
            </p>
          </section>

          <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <div className="flex flex-col rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs xl:col-span-8">
              <div className="mb-3">
                <h2 className="text-sm font-bold text-slate-900">
                  Mapa comunal
                </h2>
                <p className="text-xs text-slate-500">
                  {ticketDestacado
                    ? `Punto #${ticketDestacado.id} seleccionado · ${
                        ticketDestacado.direccion ||
                        "Av. Principal 1840, San Joaquín"
                      }`
                    : "Selecciona un punto en el mapa"}
                </p>
              </div>

              <div className="relative h-[430px] w-full overflow-hidden rounded-xl border border-slate-200">
                <MapaComunal
                  tickets={tickets}
                  ticketActivo={ticketActivo}
                  onSelectTicket={setTicketActivo}
                  onAprobarDespacho={handleAprobarDespacho}
                  aprobandoId={aprobandoId}
                />

                {ticketDestacado && (
                  <div className="pointer-events-none absolute bottom-4 left-1/2 z-[400] -translate-x-1/2">
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-navy px-3 py-1.5 text-[11px] font-bold text-white shadow-md">
                      #{ticketDestacado.id} · RIESGO{" "}
                      {(ticketDestacado.riesgo || "CRÍTICO").toUpperCase()}{" "}
                      ↗
                    </span>
                  </div>
                )}
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] text-slate-500">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-critico" />
                  Contacto
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-medio" />
                  Cerca (&lt;1 m aprox.)
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-bajo" />
                  Despejado
                </span>
                <span>· Mapa interactivo</span>
              </div>
            </div>

            <div className="flex flex-col rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs xl:col-span-4">
              <h2 className="text-sm font-bold text-slate-900">
                Actividad del agente
              </h2>

              <div className="mt-3 rounded-xl border border-amber-200 bg-[#FEF9EC] p-3.5">
                <p className="text-xs font-bold text-slate-900">
                  Ticket #{ticketDestacado?.id || 4092} —{" "}
                  {despachoSimuladoOk
                    ? "Despacho aprobado"
                    : "Esperando aprobación"}
                </p>
                <p className="mt-0.5 text-[10px] font-semibold tracking-wide text-amber-800 uppercase">
                  {despachoSimuladoOk
                    ? "EN EJECUCIÓN · PODASUR SPA"
                    : "PENDIENTE · DIRECCIÓN DE ASEO Y ORNATO"}
                </p>
              </div>

              <p className="mt-4 text-[11px] font-medium text-slate-400">
                Secuencia de demo tras aprobar
              </p>

              <div className="mt-3 space-y-3">
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                  <p className="text-[11px] font-bold text-brand">10:41</p>
                  <p className="mt-0.5 text-xs font-semibold text-slate-800">
                    Despacho aprobado por Dirección de Aseo y Ornato
                  </p>
                </div>

                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                  <p className="text-[11px] font-bold text-brand">10:42</p>
                  <p className="mt-0.5 text-xs font-semibold text-slate-800">
                    Llamada a PodaSur SpA — orden aceptada
                  </p>
                </div>

                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                  <p className="text-[11px] font-bold text-brand">10:43</p>
                  <p className="mt-0.5 text-xs font-semibold text-slate-800">
                    Oficio #88 generado para la distribuidora
                  </p>
                  <a
                    href="#oficio-88"
                    onClick={(e) => {
                      e.preventDefault();
                      alert(
                        "Oficio #88 listo: Orden de poda preventiva enviada a distribuidora y PodaSur SpA."
                      );
                    }}
                    className="mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-brand hover:underline"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Descargar PDF · Oficio #88
                  </a>
                </div>
              </div>
            </div>
          </section>

          <footer className="flex items-center justify-between pt-2 text-[11px] text-slate-400">
            <span>Entorno de demostración</span>
            <span>Datos de demostración</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
