"use client";

import { useRouter } from "next/navigation";
import React, { useEffect, useState, useMemo } from "react";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  LayoutGrid,
  FileText,
  ArrowLeftRight,
  Shield,
  Download,
  AlertCircle,
  CheckCircle2,
  Clock,
  Wind,
  Sparkles,
  ListChecks,
  LogOut,
  RefreshCw,
  PhoneCall,
} from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import LlamadaAgenteButton from "@/components/LlamadaAgenteButton";
import {
  PASOS_SEGUIMIENTO,
  ETIQUETA_ESTADO,
  puedeTransicionar,
  type Ticket,
  type EstadoTicket,
  type NivelRiesgo,
  type Contacto,
  type TipoLinea,
} from "@/contracts/typescript/contrato";
import { fetchUserRole, getRouteForRole } from "@/lib/auth";

const MapaComunal = dynamic(() => import("@/components/MapaComunal"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center rounded-xl bg-slate-100 text-sm text-slate-500">
      Cargando mapa comunal...
    </div>
  ),
});

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const USAR_DEMO_FALLBACK = process.env.NEXT_PUBLIC_DEMO_FALLBACK === "1";

const COLUMNAS_DASHBOARD =
  "id, estado, riesgo, jurisdiccion, direccion, lat, lng, foto_antes_url, foto_despues_url, analisis, clima, oficio_url, comuna_id, riesgo_detalle, empresa_id, created_at, updated_at, closed_at";

const ETIQUETA_CONTACTO: Record<Contacto, string> = {
  contacto: "Contacto directo",
  cerca: "Cerca (<1 m)",
  despejado: "Despejado",
};

const ETIQUETA_LINEA: Record<TipoLinea, string> = {
  media_tension: "Media tensión",
  baja_tension: "Baja tensión",
  telecomunicaciones: "Telecomunicaciones",
  desconocida: "Red eléctrica",
};

const BADGE_RIESGO: Record<NivelRiesgo, { texto: string; clase: string }> = {
  critico: { texto: "CRÍTICO", clase: "bg-riesgo-critico text-white" },
  medio: { texto: "MEDIO", clase: "bg-riesgo-medio text-slate-950" },
  bajo: { texto: "BAJO", clase: "bg-riesgo-bajo text-white" },
};

type EstadoRealtime = "conectando" | "conectado" | "desconectado";

function formatearFechaHoraSantiago(iso: string): string {
  return new Date(iso).toLocaleString("es-CL", {
    timeZone: "America/Santiago",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

async function cargarEjemplosFallback(): Promise<Ticket[]> {
  const [critico, bajo, recibido] = await Promise.all([
    import("@/contracts/ejemplos/ticket_critico.json"),
    import("@/contracts/ejemplos/ticket_bajo.json"),
    import("@/contracts/ejemplos/ticket_recibido.json"),
  ]);
  return [
    critico.default as Ticket,
    bajo.default as Ticket,
    recibido.default as Ticket,
  ];
}

function extraerMensajeError(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const mensajes = detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : null
        )
        .filter(Boolean);
      if (mensajes.length > 0) return mensajes.join(" · ");
    }
  }
  return `Error ${status} al aprobar el despacho`;
}

function describirPasoFlujo(paso: EstadoTicket, ticket: Ticket): string {
  switch (paso) {
    case "recibido":
      return (
        ticket.direccion ??
        `${ticket.lat.toFixed(4)}, ${ticket.lng.toFixed(4)}`
      );
    case "analizado": {
      const riesgoTxt = ticket.riesgo
        ? `Riesgo ${ticket.riesgo}`
        : "Riesgo no calculado";
      const confianzaTxt =
        ticket.analisis?.confianza != null
          ? ` · IA ${Math.round(ticket.analisis.confianza * 100)}%`
          : "";
      const vientoTxt =
        ticket.clima?.rafaga_max_kmh != null
          ? ` · Ráfaga ${Math.round(ticket.clima.rafaga_max_kmh)} km/h`
          : "";
      return `${riesgoTxt}${confianzaTxt}${vientoTxt}`;
    }
    case "aprobado":
      return "Aprobación municipal registrada";
    case "despachado":
      return "Orden aceptada por el jefe de cuadrilla";
    case "cerrado":
      return "Trabajo cerrado con evidencia posterior";
    default:
      return "";
  }
}

export default function DashboardComunalPage() {
  const router = useRouter();
  const handleCerrarSesion = async () => {
    try {
      const supabase = getSupabaseClient();
      await supabase.auth.signOut();
    } finally {
      router.replace("/");
    }
  };
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [ticketActivoId, setTicketActivoId] = useState<number | null>(null);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);
  const [modoDemoFallback, setModoDemoFallback] = useState(false);
  const [estadoRealtime, setEstadoRealtime] =
    useState<EstadoRealtime>("conectando");
  const router = useRouter();
  const handleCerrarSesion = async () => {
    try {
      const supabase = getSupabaseClient();
      await supabase.auth.signOut();
    } finally {
      router.replace("/");
    }
  };
  const [autorizado, setAutorizado] = useState(false);
  const [aprobandoId, setAprobandoId] = useState<number | null>(null);
  const [errorAprobar, setErrorAprobar] = useState<string | null>(null);
  const [reintentandoAnalisisId, setReintentandoAnalisisId] = useState<number | null>(null);
  const [avisoAnalisis, setAvisoAnalisis] = useState<string | null>(null);
  const [llamadaActivaTicketId, setLlamadaActivaTicketId] = useState<
    number | null
  >(null);
  const [llamandoId, setLlamandoId] = useState<number | null>(null);
  const [resultadoLlamada, setResultadoLlamada] = useState<{
    ticketId: number;
    tipo: "ok" | "error";
    texto: string;
  } | null>(null);

  useEffect(() => {
    let montado = true;
    let enDemo = false;
    let channel: ReturnType<
      ReturnType<typeof getSupabaseClient>["channel"]
    > | null = null;

    async function activarFallback(mensajeError?: string) {
      if (USAR_DEMO_FALLBACK) {
        const ejemplos = await cargarEjemplosFallback();
        if (!montado) return;
        enDemo = true;
        setTickets(ejemplos);
        setTicketActivoId(ejemplos[0]?.id ?? null);
        setModoDemoFallback(true);
      } else if (mensajeError) {
        setErrorCarga(mensajeError);
      }
    }

    async function iniciar() {
      let supabase;
      try {
        supabase = getSupabaseClient();
      } catch (e) {
        if (!montado) return;
        setEstadoRealtime("desconectado");
        await activarFallback(
          e instanceof Error ? e.message : "Error de configuración de Supabase"
        );
        if (montado) setCargando(false);
        return;
      }

      const {
        data: { session },
        error: sessionError,
      } = await supabase.auth.getSession();

      if (!montado) return;

      if (sessionError || !session?.user?.id) {
        router.replace("/");
        return;
      }

      const role = await fetchUserRole(session.user.id);
      if (!montado) return;

      if (role !== "admin_municipal" && role !== "inspector_municipal") {
        router.replace(getRouteForRole(role));
        return;
      }

      setAutorizado(true);

      channel = supabase
        .channel("dashboard-tickets-realtime")
        .on(
          "postgres_changes",
          { event: "*", schema: "public", table: "tickets" },
          (payload) => {
            if (!montado) return;
            if (payload.eventType === "INSERT") {
              const nuevo = payload.new as Ticket;
              const reemplazandoDemo = enDemo;
              enDemo = false;
              setModoDemoFallback(false);
              setTickets((prev) =>
                reemplazandoDemo
                  ? [nuevo]
                  : prev.some((t) => t.id === nuevo.id)
                  ? prev
                  : [nuevo, ...prev]
              );
              setTicketActivoId((prevId) =>
                reemplazandoDemo ? nuevo.id : prevId ?? nuevo.id
              );
            } else if (payload.eventType === "UPDATE") {
              const actualizado = payload.new as Ticket;
              setTickets((prev) =>
                prev.map((t) => (t.id === actualizado.id ? actualizado : t))
              );
            } else if (payload.eventType === "DELETE") {
              const eliminado = payload.old as { id?: number };
              if (eliminado?.id != null) {
                setTickets((prev) => prev.filter((t) => t.id !== eliminado.id));
                setTicketActivoId((prevId) =>
                  prevId === eliminado.id ? null : prevId
                );
              }
            }
          }
        )
        .subscribe((status) => {
          if (!montado) return;
          if (status === "SUBSCRIBED") {
            setEstadoRealtime("conectado");
          } else if (
            status === "CHANNEL_ERROR" ||
            status === "TIMED_OUT" ||
            status === "CLOSED"
          ) {
            setEstadoRealtime("desconectado");
          }
        });

      const { data, error } = await supabase
        .from("tickets")
        .select(COLUMNAS_DASHBOARD)
        .order("created_at", { ascending: false });

      if (!montado) return;

      if (error) {
        await activarFallback(
          `No se pudieron cargar los tickets: ${error.message}`
        );
        if (montado) setCargando(false);
        return;
      }

      const lista = (data ?? []) as unknown as Ticket[];
      if (lista.length === 0) {
        await activarFallback();
      } else {
        enDemo = false;
        setTickets(lista);
        setTicketActivoId((prevId) => prevId ?? lista[0]?.id ?? null);
        setModoDemoFallback(false);
      }
      if (montado) setCargando(false);
    }

    void iniciar();

    return () => {
      montado = false;
      if (channel) {
        try {
          getSupabaseClient().removeChannel(channel);
        } catch {
          // Ignorar si no está configurado
        }
      }
    };
  }, [router]);

  const handleAprobarDespacho = async (ticketId: number) => {
    setAprobandoId(ticketId);
    setErrorAprobar(null);
    try {
      const res = await fetch(`${API_URL}/api/tickets/${ticketId}/aprobar`, {
        method: "POST",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(
          res.status === 409
            ? "El ticket ya cambió de estado. Recarga para ver el estado actual."
            : extraerMensajeError(body, res.status)
        );
      }
      const actualizado: Ticket = await res.json();
      setTickets((prev) =>
        prev.map((t) => (t.id === actualizado.id ? actualizado : t))
      );
    } catch (e) {
      setErrorAprobar(
        e instanceof Error ? e.message : "No se pudo aprobar el despacho"
      );
    } finally {
      setAprobandoId(null);
    }
  };

  const handleReintentarAnalisis = async (ticketId: number) => {
    setReintentandoAnalisisId(ticketId);
    setErrorAprobar(null);
    setAvisoAnalisis(null);
    try {
      const supabase = getSupabaseClient();
      const {
        data: { session },
      } = await supabase.auth.getSession();
      const headers: Record<string, string> = {};
      if (session?.access_token) {
        headers.Authorization = `Bearer ${session.access_token}`;
      }
      const res = await fetch(`${API_URL}/api/tickets/${ticketId}/analizar`, {
        method: "POST",
        headers,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(extraerMensajeError(body, res.status));
      }
      setAvisoAnalisis(
        "Análisis encolado. El ticket se actualizará automáticamente al finalizar."
      );
    } catch (e) {
      setErrorAprobar(
        e instanceof Error ? e.message : "No se pudo reintentar el análisis"
      );
    } finally {
      setReintentandoAnalisisId(null);
    }
  };

  const handleReintentarLlamada = async (ticketId: number) => {
    setLlamandoId(ticketId);
    setResultadoLlamada(null);
    try {
      const headers: Record<string, string> = {};
      try {
        const supabase = getSupabaseClient();
        const {
          data: { session },
        } = await supabase.auth.getSession();
        if (session?.access_token) {
          headers.Authorization = `Bearer ${session.access_token}`;
        }
      } catch {
        // Sin sesión configurada; el backend responderá 401/403 si corresponde
      }

      const res = await fetch(`${API_URL}/api/tickets/${ticketId}/llamar`, {
        method: "POST",
        headers,
      });
      const body = await res.json().catch(() => null);

      if (!res.ok) {
        const msg =
          res.status === 401 || res.status === 403
            ? "Inicia sesión con una cuenta municipal para reintentar la llamada."
            : res.status === 409
            ? "El ticket ya no está en estado aprobado."
            : extraerMensajeError(body, res.status);
        setResultadoLlamada({ ticketId, tipo: "error", texto: msg });
        return;
      }

      const triggered = Boolean(
        body && typeof body === "object" && (body as { triggered?: unknown }).triggered
      );
      const reason =
        body && typeof body === "object" && typeof (body as { reason?: unknown }).reason === "string"
          ? (body as { reason: string }).reason
          : null;

      if (triggered) {
        setResultadoLlamada({
          ticketId,
          tipo: "ok",
          texto: "Llamada de despacho iniciada correctamente.",
        });
      } else {
        const detalle =
          reason === "unconfigured"
            ? "Llamada telefónica no configurada. El jefe de cuadrilla puede aceptar la orden desde /cuadrilla."
            : `No se pudo completar la llamada (${reason ?? "error desconocido"}).`;
        setResultadoLlamada({ ticketId, tipo: "error", texto: detalle });
      }
    } catch (e) {
      setResultadoLlamada({
        ticketId,
        tipo: "error",
        texto:
          e instanceof Error ? e.message : "Error de red al reintentar la llamada.",
      });
    } finally {
      setLlamandoId(null);
    }
  };

  const kpis = useMemo(
    () => ({
      detectados: tickets.filter(
        (t) => t.estado !== "descartado" && t.estado !== "cerrado"
      ).length,
      despachados: tickets.filter((t) =>
        ["aprobado", "despachado", "cerrado"].includes(t.estado)
      ).length,
      oficios: tickets.filter((t) => Boolean(t.oficio_url)).length,
      cerrados: tickets.filter((t) => t.estado === "cerrado").length,
    }),
    [tickets]
  );

  const tiempoPromedioResolucion = useMemo(() => {
    const cerradosConFecha = tickets.filter(
      (t) => t.estado === "cerrado" && t.closed_at && t.created_at
    );
    if (cerradosConFecha.length === 0) return "—";
    const totalMs = cerradosConFecha.reduce((acc, t) => {
      const inicio = new Date(t.created_at).getTime();
      const fin = new Date(t.closed_at as string).getTime();
      if (Number.isNaN(inicio) || Number.isNaN(fin) || fin < inicio) return acc;
      return acc + (fin - inicio);
    }, 0);
    const promedioMin = Math.round(totalMs / cerradosConFecha.length / 60000);
    if (promedioMin < 60) return `${promedioMin} min`;
    const horas = (promedioMin / 60).toFixed(1);
    return `${horas} h`;
  }, [tickets]);

  const criticosActivos = useMemo(
    () =>
      tickets.filter((t) => t.riesgo === "critico" && t.estado !== "cerrado")
        .length,
    [tickets]
  );

  const ticketDestacado = useMemo(
    () => tickets.find((t) => t.id === ticketActivoId) ?? tickets[0] ?? null,
    [tickets, ticketActivoId]
  );

  const estadoConexionTexto = errorCarga
    ? "Sin conexión a Supabase"
    : modoDemoFallback
    ? "Mostrando contratos de ejemplo"
    : estadoRealtime === "conectado"
    ? "Conectado a Supabase Realtime"
    : estadoRealtime === "desconectado"
    ? "Realtime desconectado"
    : "Conectando en tiempo real...";

  const badgeHeader = errorCarga
    ? {
        texto: "ERROR DE CONEXIÓN",
        clase: "border-red-200 bg-red-50 text-riesgo-critico",
      }
    : modoDemoFallback || estadoRealtime === "desconectado"
    ? {
        texto: modoDemoFallback
          ? "MODO EJEMPLO · CONTRATOS"
          : "REALTIME DESCONECTADO",
        clase: "border-amber-200 bg-amber-50 text-amber-950",
      }
    : estadoRealtime === "conectado"
    ? {
        texto: "MONITOREO EN VIVO",
        clase: "border-emerald-200 bg-emerald-50/90 text-emerald-800",
      }
    : {
        texto: "SINCRONIZANDO",
        clase: "border-amber-200 bg-amber-50 text-amber-950",
      };

  const puedeAprobarDestacado = ticketDestacado
    ? puedeTransicionar(ticketDestacado.estado, "aprobado")
    : false;

  const badgeRiesgoDestacado = ticketDestacado?.riesgo
    ? BADGE_RIESGO[ticketDestacado.riesgo]
    : null;

  const indiceEstadoDestacado = ticketDestacado
    ? PASOS_SEGUIMIENTO.indexOf(
        ticketDestacado.estado as (typeof PASOS_SEGUIMIENTO)[number]
      )
    : -1;

  if (!autorizado && !errorCarga && !modoDemoFallback) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen flex items-center justify-center bg-surface-muted text-xs text-slate-500"
      >
        Verificando sesión municipal...
      </div>
    );
  }

  return (
    <div className="min-h-screen flex bg-surface-muted text-ink">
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
              <div
                aria-current="page"
                className="flex items-center gap-2.5 rounded-lg bg-brand px-3 py-2.5 font-semibold text-white"
              >
                <LayoutGrid className="h-4 w-4" />
                Vista comunal
              </div>
              {ticketDestacado && (
                <Link
                  href={`/ticket/${ticketDestacado.id}`}
                  className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
                >
                  <FileText className="h-4 w-4" />
                  Seguimiento ticket #{ticketDestacado.id}
                </Link>
              )}
              <Link
                href="/"
                className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
              >
                <ArrowLeftRight className="h-4 w-4" />
                Cambiar perfil
              </Link>
              <button
                type="button"
                onClick={handleCerrarSesion}
                className="mt-1 flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
              >
                <LogOut className="h-4 w-4" />
                Cerrar sesión
              </button>
            </nav>
          </div>

          <div className="mt-8 rounded-xl border border-slate-800 bg-slate-900/90 p-3.5">
            <p className="text-[10px] font-bold tracking-wider text-amber-400 uppercase">
              {modoDemoFallback ? "FALLBACK DEMO ACTIVO" : "ENTORNO OPERATIVO"}
            </p>
            <p className="mt-1 text-xs text-slate-300">{estadoConexionTexto}</p>
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <main className="mx-auto w-full max-w-[1360px] flex-1 space-y-4 p-5 sm:p-7">
          <div className="flex items-center justify-end gap-2 lg:hidden">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeftRight className="h-3.5 w-3.5" />
              Cambiar perfil
            </Link>
            <button
              type="button"
              onClick={handleCerrarSesion}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              Cerrar sesión
            </button>
          </div>
          <header className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-[11px] font-bold tracking-wider text-brand uppercase">
                03 / MUNICIPALIDAD
              </p>
              <h1 className="mt-0.5 text-2xl font-bold tracking-tight text-slate-900">
                Dashboard comunal
              </h1>
              <p className="text-xs text-slate-500">
                Panel municipal
              </p>
            </div>

            <div className={`rounded-xl border px-4 py-2.5 text-right ${badgeHeader.clase}`}>
              <p className="text-[11px] font-bold tracking-wide uppercase">
                {badgeHeader.texto}
              </p>
              <p className="text-[11px] opacity-85">
                Aprobación humana antes del despacho
              </p>
            </div>
          </header>

          {errorCarga && (
            <section
              role="alert"
              className="flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-riesgo-critico"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorCarga}</span>
            </section>
          )}

          {/* 4 KPIs reales */}
          <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {cargando ? "—" : kpis.detectados}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">
                Reportes activos abiertos
              </p>
            </div>
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {cargando ? "—" : kpis.despachados}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">
                Despachos aprobados
              </p>
            </div>
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {cargando ? "—" : kpis.oficios}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">Oficios emitidos</p>
            </div>
            <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
              <p className="text-3xl font-bold text-slate-900">
                {cargando ? "—" : kpis.cerrados}
              </p>
              <p className="mt-1.5 text-xs text-slate-500">Tickets cerrados</p>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200/90 bg-white px-5 py-3.5 shadow-2xs flex items-center justify-between">
            <span className="text-xs font-medium text-slate-600">
              Tiempo promedio de resolución
            </span>
            <span className="text-sm font-bold text-slate-900">
              {cargando ? "—" : tiempoPromedioResolucion}
            </span>
          </section>

          <section className="rounded-xl border border-amber-200 bg-warning-soft px-5 py-3.5">
            <p className="text-xs font-bold text-amber-900">
              {criticosActivos > 0
                ? `Priorización activa — ${criticosActivos} ${
                    criticosActivos === 1 ? "punto crítico" : "puntos críticos"
                  } en seguimiento`
                : "Monitoreo meteorológico y de arbolado activo"}
            </p>
            <p className="mt-0.5 text-[11px] text-amber-800/80">
              Cálculo de riesgo basado en análisis visual y pronóstico Open-Meteo
              a 72 h
            </p>
          </section>

          {/* GRID MAPA (7 cols) + TARJETA DETALLE Y FLUJO DE ESTADO (5 cols) */}
          <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <div className="flex flex-col rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs xl:col-span-7">
              <div className="mb-3">
                <h2 className="text-sm font-bold text-slate-900">
                  Mapa comunal
                </h2>
                <p className="text-xs text-slate-500">
                  {cargando
                    ? "Cargando reportes desde Supabase..."
                    : ticketDestacado
                    ? `Punto #${ticketDestacado.id} seleccionado · ${
                        ticketDestacado.direccion ??
                        `${ticketDestacado.lat.toFixed(4)}, ${ticketDestacado.lng.toFixed(4)}`
                      }`
                    : "Aún no hay tickets registrados en la base de datos"}
                </p>
              </div>

              <div className="relative h-[470px] w-full overflow-hidden rounded-xl border border-slate-200">
                <MapaComunal
                  tickets={tickets}
                  ticketActivo={ticketDestacado}
                  onSelectTicket={(t) => {
                    setErrorAprobar(null);
                    setTicketActivoId(t.id);
                  }}
                  onAprobarDespacho={handleAprobarDespacho}
                  aprobandoId={aprobandoId}
                  errorAprobar={null}
                />

                {ticketDestacado && (
                  <div className="pointer-events-none absolute bottom-4 left-1/2 z-[400] -translate-x-1/2">
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-navy px-3 py-1.5 text-[11px] font-bold text-white shadow-md">
                      #{ticketDestacado.id} ·{" "}
                      {badgeRiesgoDestacado
                        ? `RIESGO ${badgeRiesgoDestacado.texto}`
                        : ETIQUETA_ESTADO[ticketDestacado.estado].toUpperCase()}
                    </span>
                  </div>
                )}
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] text-slate-500">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-critico" />
                  Crítico
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-medio" />
                  Medio
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-bajo" />
                  Bajo
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-riesgo-pendiente" />
                  Sin evaluar
                </span>
              </div>
            </div>

            {/* COLUMNA DERECHA: TARJETA DE DETALLE + FLUJO DEL TICKET */}
            <div className="flex flex-col gap-4 xl:col-span-5">
              {/* 1. Tarjeta lateral de detalle del ticket */}
              <div className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs space-y-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[10px] font-bold tracking-wider text-brand uppercase">
                      DETALLE DEL PUNTO SELECCIONADO
                    </p>
                    <h2 className="text-base font-bold text-slate-900">
                      {ticketDestacado
                        ? `Ticket #${ticketDestacado.id} · ${
                            ETIQUETA_ESTADO[ticketDestacado.estado]
                          }`
                        : "Sin ticket seleccionado"}
                    </h2>
                  </div>

                  {badgeRiesgoDestacado && (
                    <span
                      className={`${badgeRiesgoDestacado.clase} rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase`}
                    >
                      {badgeRiesgoDestacado.texto}
                    </span>
                  )}
                </div>

                {ticketDestacado ? (
                  <>
                    {ticketDestacado.foto_antes_url && (
                      <div className="h-36 w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={ticketDestacado.foto_antes_url}
                          alt={`Evidencia visual del ticket #${ticketDestacado.id}`}
                          className="h-full w-full object-cover"
                        />
                      </div>
                    )}

                    <p className="text-xs text-slate-600">
                      {ticketDestacado.direccion ??
                        `${ticketDestacado.lat.toFixed(4)}, ${ticketDestacado.lng.toFixed(4)}`}
                    </p>

                    <div className="grid grid-cols-2 gap-2.5 rounded-xl bg-slate-50 p-3 text-xs">
                      <div className="space-y-0.5">
                        <span className="flex items-center gap-1 text-[10px] font-semibold text-slate-400 uppercase">
                          <Sparkles className="h-3 w-3 text-brand" />
                          Análisis IA
                        </span>
                        <p className="font-semibold text-slate-800">
                          {ticketDestacado.analisis
                            ? `${
                                ETIQUETA_CONTACTO[
                                  ticketDestacado.analisis.contacto
                                ]
                              } (${Math.round(
                                ticketDestacado.analisis.confianza * 100
                              )}%)`
                            : "Pendiente"}
                        </p>
                        {ticketDestacado.analisis && (
                          <p className="text-[11px] text-slate-500">
                            {
                              ETIQUETA_LINEA[
                                ticketDestacado.analisis.tipo_linea
                              ]
                            }
                          </p>
                        )}
                      </div>

                      <div className="space-y-0.5">
                        <span className="flex items-center gap-1 text-[10px] font-semibold text-slate-400 uppercase">
                          <Wind className="h-3 w-3 text-amber-600" />
                          Clima (72 h)
                        </span>
                        <p className="font-semibold text-slate-800">
                          {ticketDestacado.clima?.rafaga_max_kmh != null
                            ? `Ráfaga ${Math.round(
                                ticketDestacado.clima.rafaga_max_kmh
                              )} km/h`
                            : "—"}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {ticketDestacado.jurisdiccion === "municipal"
                            ? "Jurisdicción municipal"
                            : ticketDestacado.jurisdiccion === "electrica"
                            ? "Contratista eléctrica"
                            : "Jurisdicción pendiente"}
                        </p>
                      </div>
                    </div>

                    {ticketDestacado.analisis?.descripcion && (
                      <p className="text-xs leading-relaxed text-slate-600">
                        {ticketDestacado.analisis.descripcion}
                      </p>
                    )}

                    {errorAprobar && (
                      <p
                        role="alert"
                        className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-riesgo-critico"
                      >
                        {errorAprobar}
                      </p>
                    )}

                    {avisoAnalisis && (
                      <p
                        role="status"
                        className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700"
                      >
                        {avisoAnalisis}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {puedeAprobarDestacado ? (
                        <button
                          type="button"
                          disabled={aprobandoId === ticketDestacado.id}
                          onClick={() =>
                            handleAprobarDespacho(ticketDestacado.id)
                          }
                          className="flex-1 rounded-xl bg-brand px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-brand-hover disabled:opacity-50"
                        >
                          {aprobandoId === ticketDestacado.id
                            ? "Aprobando despacho..."
                            : "Aprobar despacho"}
                        </button>
                      ) : ticketDestacado.estado === "recibido" ? (
                        <button
                          type="button"
                          disabled={reintentandoAnalisisId === ticketDestacado.id}
                          onClick={() =>
                            handleReintentarAnalisis(ticketDestacado.id)
                          }
                          className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-amber-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-amber-700 disabled:opacity-50"
                        >
                          <RefreshCw
                            className={`h-3.5 w-3.5 ${
                              reintentandoAnalisisId === ticketDestacado.id
                                ? "animate-spin"
                                : ""
                            }`}
                          />
                          {reintentandoAnalisisId === ticketDestacado.id
                            ? "Reintentando análisis..."
                            : "Reintentar análisis"}
                        </button>
                      ) : (
                        <div className="flex-1 rounded-xl bg-emerald-50 px-3 py-2.5 text-center text-xs font-semibold text-emerald-700">
                          Estado actual: {ETIQUETA_ESTADO[ticketDestacado.estado]}
                        </div>
                      )}

                      {ticketDestacado.oficio_url && (
                        <a
                          href={ticketDestacado.oficio_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Oficio PDF
                        </a>
                      )}
                    </div>

                    {(ticketDestacado.estado === "aprobado" ||
                      llamadaActivaTicketId === ticketDestacado.id) && (
                      <LlamadaAgenteButton
                        ticketId={ticketDestacado.id}
                        apiUrl={API_URL}
                        onEstadoChange={(activa) =>
                          setLlamadaActivaTicketId(
                            activa ? ticketDestacado.id : null
                          )
                        }
                      />
                    )}

                    {ticketDestacado.estado === "aprobado" && (
                      <div className="space-y-2 pt-1">
                        <button
                          type="button"
                          disabled={llamandoId === ticketDestacado.id}
                          onClick={() =>
                            handleReintentarLlamada(ticketDestacado.id)
                          }
                          className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-800 transition hover:bg-slate-50 disabled:opacity-50"
                        >
                          <PhoneCall className="h-3.5 w-3.5 text-brand" />
                          {llamandoId === ticketDestacado.id
                            ? "Reintentando llamada..."
                            : "Reintentar llamada"}
                        </button>

                        {resultadoLlamada &&
                          resultadoLlamada.ticketId === ticketDestacado.id && (
                            <p
                              role={
                                resultadoLlamada.tipo === "error"
                                  ? "alert"
                                  : "status"
                              }
                              className={`rounded-lg border px-3 py-2 text-xs font-medium ${
                                resultadoLlamada.tipo === "ok"
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                                  : "border-amber-200 bg-amber-50 text-amber-900"
                              }`}
                            >
                              {resultadoLlamada.texto}
                            </p>
                          )}
                      </div>
                    )}
                  </>
                ) : (
                  <p className="text-xs text-slate-500">
                    Selecciona un marcador en el mapa para inspeccionar su
                    evidencia, clima y aprobar su despacho.
                  </p>
                )}
              </div>

              {/* 2. Checklist de estado del ticket */}
              <div className="flex-1 rounded-xl border border-slate-200/90 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold text-slate-900">
                    Progreso del ticket
                  </h2>
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-brand">
                    <ListChecks className="h-3.5 w-3.5" />
                    Flujo operativo
                  </span>
                </div>

                {ticketDestacado ? (
                  ticketDestacado.estado === "descartado" ? (
                    <div className="mt-3.5 space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
                      <p className="font-bold">
                        {ETIQUETA_ESTADO.descartado}
                      </p>
                      <p>
                        Recibido el{" "}
                        {formatearFechaHoraSantiago(ticketDestacado.created_at)}
                      </p>
                      <p>
                        Última actualización ·{" "}
                        {formatearFechaHoraSantiago(ticketDestacado.updated_at)}
                      </p>
                    </div>
                  ) : (
                    <ol className="mt-3.5 space-y-2.5">
                      {PASOS_SEGUIMIENTO.map(
                        (paso: EstadoTicket, idx: number) => {
                          const completado = idx <= indiceEstadoDestacado;
                          const esActual = idx === indiceEstadoDestacado;
                          const marcaTiempo =
                            paso === "recibido"
                              ? formatearFechaHoraSantiago(
                                  ticketDestacado.created_at
                                )
                              : esActual
                              ? `Última actualización · ${formatearFechaHoraSantiago(
                                  ticketDestacado.updated_at
                                )}`
                              : null;

                          return (
                            <li
                              key={paso}
                              aria-current={esActual ? "step" : undefined}
                              className={`flex items-start gap-2.5 rounded-xl border p-3 ${
                                completado
                                  ? "border-slate-200 bg-slate-50/70"
                                  : "border-slate-200/70 bg-white"
                              }`}
                            >
                              <span className="sr-only">
                                {completado ? "completado" : "pendiente"}
                              </span>
                              {completado ? (
                                <CheckCircle2
                                  className={`mt-0.5 h-4 w-4 shrink-0 ${
                                    esActual
                                      ? "text-brand"
                                      : "text-emerald-600"
                                  }`}
                                />
                              ) : (
                                <Clock className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
                              )}
                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center justify-between gap-1">
                                  <p
                                    className={`text-xs font-semibold ${
                                      completado ? "text-slate-800" : "text-slate-600"
                                    }`}
                                  >
                                    {ETIQUETA_ESTADO[paso]}
                                  </p>
                                  {marcaTiempo && (
                                    <span className="text-[10px] font-semibold text-brand">
                                      {marcaTiempo}
                                    </span>
                                  )}
                                </div>
                                <p className="mt-0.5 text-[11px] text-slate-500">
                                  {completado
                                    ? describirPasoFlujo(paso, ticketDestacado)
                                    : "Pendiente"}
                                </p>
                              </div>
                            </li>
                          );
                        }
                      )}
                    </ol>
                  )
                ) : (
                  <p className="mt-3 text-xs text-slate-500">
                    Sin eventos registrados todavía.
                  </p>
                )}
              </div>
            </div>
          </section>

          <footer className="flex items-center justify-between pt-2 text-[11px] text-slate-400">
            <span>GuardaRed · Panel municipal</span>
            <span>{estadoConexionTexto}</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
