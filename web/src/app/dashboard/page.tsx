"use client";

import React, { useEffect, useState, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  LayoutGrid,
  FileText,
  Shield,
  ShieldCheck,
  Download,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Wind,
  CloudLightning,
  ScanSearch,
  LogOut,
  RefreshCw,
  PhoneCall,
  Maximize2,
  Minimize2,
  Expand,
  ChevronRight,
  QrCode,
  ArrowUpRight,
} from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import LlamadaAgenteButton from "@/components/LlamadaAgenteButton";
import { SimuladorTemporalBar } from "@/components/SimuladorTemporalBar";
import { ComparadorAntesDespues } from "@/components/ComparadorAntesDespues";
import { ModalQrTicket } from "@/components/ModalQrTicket";
import { MedidorRiesgoIA } from "@/components/MedidorRiesgoIA";
import {
  ESCENARIO_REAL,
  PASOS_FRENTE_72H,
  evaluarTicketEnTemporal,
  formatearDecimalCl,
  resumirSimulacion,
  type EscenarioTemporal,
  type EvaluacionTemporal,
} from "@/lib/simulador";
import { calcularRutaPreventiva } from "@/lib/ruta";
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
import { Button, Card, PantallaCargando, RiskBadge, clasesBoton } from "@/components/ui";
import { estadoVerificacion, TEXTO_VERIFICACION } from "@/lib/verificacion";

const MapaComunal = dynamic(() => import("@/components/MapaComunal"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center rounded-xl bg-slate-100 text-sm text-slate-600">
      Cargando mapa…
    </div>
  ),
});

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const USAR_DEMO_FALLBACK = process.env.NEXT_PUBLIC_DEMO_FALLBACK === "1";

const COLUMNAS_BASE =
  "id, estado, riesgo, jurisdiccion, direccion, lat, lng, foto_antes_url, foto_despues_url, analisis, clima, oficio_url, comuna_id, riesgo_detalle, empresa_id, created_at, updated_at, closed_at";
// `verificacion` llega con la migración 005; si aún no se aplicó, se reintenta sin ella.
const COLUMNAS_DASHBOARD = `${COLUMNAS_BASE}, verificacion`;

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

const ORDEN_ESTADO: Record<EstadoTicket, number> = {
  analizado: 0,
  recibido: 1,
  aprobado: 2,
  despachado: 3,
  cerrado: 4,
  descartado: 5,
};
const ORDEN_RIESGO: Record<NivelRiesgo, number> = { critico: 0, medio: 1, bajo: 2 };

/** Urgencia: primero lo que espera una decisión municipal, y dentro de eso, lo más riesgoso. */
function compararUrgencia(a: Ticket, b: Ticket): number {
  const e = ORDEN_ESTADO[a.estado] - ORDEN_ESTADO[b.estado];
  if (e !== 0) return e;
  const ra = a.riesgo ? ORDEN_RIESGO[a.riesgo] : 3;
  const rb = b.riesgo ? ORDEN_RIESGO[b.riesgo] : 3;
  if (ra !== rb) return ra - rb;
  return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
}

function etiquetaSituacion(t: Ticket): string {
  if (t.estado === "analizado") return "Espera tu aprobación";
  if (t.estado === "recibido") return "Análisis pendiente";
  if (t.estado === "despachado") {
    const v = estadoVerificacion(t);
    return v === "sin_foto" ? ETIQUETA_ESTADO.despachado : TEXTO_VERIFICACION[v];
  }
  return ETIQUETA_ESTADO[t.estado];
}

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
        ? `Riesgo ${ticket.riesgo === "critico" ? "crítico" : ticket.riesgo}`
        : "Riesgo no calculado";
      const confianzaTxt =
        ticket.analisis?.confianza != null
          ? ` · Confianza ${Math.round(ticket.analisis.confianza * 100)}%`
          : "";
      const vientoTxt =
        ticket.clima?.rafaga_max_kmh != null
          ? ` · Ráfaga ${Math.round(ticket.clima.rafaga_max_kmh)} km/h`
          : "";
      return `${riesgoTxt}${confianzaTxt}${vientoTxt}`;
    }
    case "aprobado":
      return "Aprobación municipal registrada";
    case "despachado": {
      const v = estadoVerificacion(ticket);
      if (v === "en_verificacion") return "Foto del después recibida, en verificación";
      if (v === "rechazada")
        return `Foto rechazada: ${ticket.verificacion?.descripcion ?? "se pidió otra"}`;
      return "Orden aceptada por el jefe de cuadrilla";
    }
    case "cerrado":
      return "Despeje verificado con la foto del después";
    default:
      return "";
  }
}

export default function DashboardComunalPage() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [ticketActivoId, setTicketActivoId] = useState<number | null>(null);
  const [enfoque, setEnfoque] = useState<{ id: number; n: number } | null>(null);
  const [verTodos, setVerTodos] = useState(0);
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
  const [escenarioTemporal, setEscenarioTemporal] =
    useState<EscenarioTemporal>(ESCENARIO_REAL);
  const [reproduciendoFrente, setReproduciendoFrente] = useState(false);
  const [pasoFrenteIdx, setPasoFrenteIdx] = useState<number | null>(null);
  const [rutaActiva, setRutaActiva] = useState(false);
  const [mapaExpandido, setMapaExpandido] = useState(false);
  const [mostrarQrModal, setMostrarQrModal] = useState(false);
  const mapaCardRef = useRef<HTMLDivElement | null>(null);

  const handleCambioEscenario = (nuevo: EscenarioTemporal) => {
    setReproduciendoFrente(false);
    if (!nuevo.activo) {
      setPasoFrenteIdx(null);
    }
    setEscenarioTemporal(nuevo);
  };

  const iniciarOAlternarPlay72h = () => {
    if (reproduciendoFrente) {
      setReproduciendoFrente(false);
      return;
    }
    const reiniciar =
      pasoFrenteIdx === null || pasoFrenteIdx >= PASOS_FRENTE_72H.length - 1;
    const inicio = reiniciar ? 0 : pasoFrenteIdx;
    const paso = PASOS_FRENTE_72H[inicio];
    setPasoFrenteIdx(inicio);
    setEscenarioTemporal({
      activo: true,
      preset: inicio === PASOS_FRENTE_72H.length - 1 ? "ago2024" : "personalizado",
      rafagaKmh: paso.rafagaKmh,
      lluviaMm: paso.lluviaMm,
    });
    setReproduciendoFrente(true);
  };

  const toggleTemporalRapido = () => {
    if (escenarioTemporal.activo) {
      setReproduciendoFrente(false);
      setPasoFrenteIdx(null);
      setEscenarioTemporal(ESCENARIO_REAL);
      return;
    }
    const paso0 = PASOS_FRENTE_72H[0];
    setPasoFrenteIdx(0);
    setEscenarioTemporal({
      activo: true,
      preset: "personalizado",
      rafagaKmh: paso0.rafagaKmh,
      lluviaMm: paso0.lluviaMm,
    });
    setReproduciendoFrente(true);
    mapaCardRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  useEffect(() => {
    if (!reproduciendoFrente) return;
    const actual = pasoFrenteIdx ?? 0;
    if (actual >= PASOS_FRENTE_72H.length - 1) return;
    const id = window.setTimeout(() => {
      const siguiente = actual + 1;
      const paso = PASOS_FRENTE_72H[siguiente];
      const esFinal = siguiente === PASOS_FRENTE_72H.length - 1;
      setPasoFrenteIdx(siguiente);
      setEscenarioTemporal({
        activo: true,
        preset: esFinal ? "ago2024" : "personalizado",
        rafagaKmh: paso.rafagaKmh,
        lluviaMm: paso.lluviaMm,
      });
      if (esFinal) {
        setReproduciendoFrente(false);
      }
    }, 520);
    return () => window.clearTimeout(id);
  }, [reproduciendoFrente, pasoFrenteIdx]);

  useEffect(() => {
    if (!mapaExpandido) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !mostrarQrModal) {
        setMapaExpandido(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mapaExpandido, mostrarQrModal]);

  const seleccionar = (t: Ticket, enfocar: boolean) => {
    setErrorAprobar(null);
    setAvisoAnalisis(null);
    setTicketActivoId(t.id);
    if (enfocar) setEnfoque((prev) => ({ id: t.id, n: (prev?.n ?? 0) + 1 }));
  };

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
        setTicketActivoId([...ejemplos].sort(compararUrgencia)[0]?.id ?? null);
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

      // Si la migración 005 (columna verificacion) aún no está aplicada, se reintenta sin ella.
      const consultar = (columnas: string) =>
        supabase
          .from("tickets")
          .select(columnas)
          .order("created_at", { ascending: false });
      let { data, error } = await consultar(COLUMNAS_DASHBOARD);
      if (error && error.message.includes("verificacion")) {
        ({ data, error } = await consultar(COLUMNAS_BASE));
      }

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
        setTicketActivoId(
          (prevId) => prevId ?? [...lista].sort(compararUrgencia)[0]?.id ?? null
        );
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
      const {
        data: { session },
      } = await getSupabaseClient().auth.getSession();
      const headers: Record<string, string> = {};
      if (session?.access_token) {
        headers.Authorization = `Bearer ${session.access_token}`;
      }
      const res = await fetch(`${API_URL}/api/tickets/${ticketId}/aprobar`, {
        method: "POST",
        headers,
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
        "Análisis en curso. El ticket se actualizará solo al terminar."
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
          texto: "Llamada de despacho iniciada.",
        });
      } else {
        const detalle =
          reason === "unconfigured"
            ? "La llamada telefónica no está configurada. El jefe de cuadrilla puede aceptar la orden desde su vista de órdenes."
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

  const evaluacionesTemporales = useMemo(() => {
    const mapa = new Map<number, EvaluacionTemporal>();
    for (const t of tickets) {
      mapa.set(t.id, evaluarTicketEnTemporal(t, escenarioTemporal));
    }
    return mapa;
  }, [tickets, escenarioTemporal]);

  const resumenSimulacion = useMemo(
    () => resumirSimulacion(tickets, evaluacionesTemporales, escenarioTemporal),
    [tickets, evaluacionesTemporales, escenarioTemporal]
  );

  const rutaPreventiva = useMemo(
    () =>
      calcularRutaPreventiva(
        tickets,
        evaluacionesTemporales,
        escenarioTemporal.activo
      ),
    [tickets, evaluacionesTemporales, escenarioTemporal.activo]
  );

  const ordenRutaPorTicket = useMemo(() => {
    const mapa = new Map<number, number>();
    if (!rutaActiva) return mapa;
    for (const p of rutaPreventiva.paradas) {
      mapa.set(p.ticket.id, p.orden);
    }
    return mapa;
  }, [rutaActiva, rutaPreventiva]);

  const ticketsOrdenados = useMemo(() => {
    if (!escenarioTemporal.activo) {
      return [...tickets].sort(compararUrgencia);
    }
    return [...tickets].sort((a, b) => {
      const e = ORDEN_ESTADO[a.estado] - ORDEN_ESTADO[b.estado];
      if (e !== 0) return e;
      const raVal = evaluacionesTemporales.get(a.id)?.nivelSimulado ?? a.riesgo;
      const rbVal = evaluacionesTemporales.get(b.id)?.nivelSimulado ?? b.riesgo;
      const ra = raVal ? ORDEN_RIESGO[raVal] : 3;
      const rb = rbVal ? ORDEN_RIESGO[rbVal] : 3;
      if (ra !== rb) return ra - rb;
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [tickets, escenarioTemporal.activo, evaluacionesTemporales]);

  const ticketNuevoCriticoDemo = useMemo(() => {
    const nuevo = ticketsOrdenados.find(
      (t) => evaluacionesTemporales.get(t.id)?.nuevoCritico
    );
    if (nuevo) return nuevo;
    return (
      ticketsOrdenados.find(
        (t) => evaluacionesTemporales.get(t.id)?.criticoActivo
      ) ?? null
    );
  }, [ticketsOrdenados, evaluacionesTemporales]);

  const ticketProtegidoDemo = useMemo(() => {
    const protegidos = ticketsOrdenados.filter(
      (t) => evaluacionesTemporales.get(t.id)?.protegidoPorPoda
    );
    const candidatos =
      protegidos.length > 0
        ? protegidos
        : ticketsOrdenados.filter((t) => t.estado === "cerrado");
    return (
      candidatos.find(
        (t) => t.foto_antes_url && t.foto_despues_url && t.oficio_url
      ) ??
      candidatos.find((t) => t.foto_antes_url && t.foto_despues_url) ??
      candidatos[0] ??
      null
    );
  }, [ticketsOrdenados, evaluacionesTemporales]);

  const kpis = useMemo(
    () => ({
      porAprobar: tickets.filter((t) => t.estado === "analizado").length,
      enTerreno: tickets.filter((t) =>
        ["aprobado", "despachado"].includes(t.estado)
      ).length,
      cerrados: tickets.filter((t) => t.estado === "cerrado").length,
      oficios: tickets.filter((t) => Boolean(t.oficio_url)).length,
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
    const horas = (promedioMin / 60).toFixed(1).replace(".", ",");
    return `${horas} h`;
  }, [tickets]);

  const criticosPorAprobar = useMemo(
    () =>
      ticketsOrdenados.filter(
        (t) => t.riesgo === "critico" && t.estado === "analizado"
      ),
    [ticketsOrdenados]
  );

  const ticketDestacado = useMemo(
    () =>
      tickets.find((t) => t.id === ticketActivoId) ?? ticketsOrdenados[0] ?? null,
    [tickets, ticketActivoId, ticketsOrdenados]
  );

  const estadoConexionTexto = errorCarga
    ? "Sin conexión con la base de datos"
    : modoDemoFallback
    ? "Mostrando datos de ejemplo"
    : estadoRealtime === "conectado"
    ? "Actualización en vivo"
    : estadoRealtime === "desconectado"
    ? "Sin actualización en vivo: recarga para ver cambios"
    : "Conectando…";

  const badgeHeader = errorCarga
    ? { texto: "Sin conexión", clase: "border-red-200 bg-red-50 text-red-800" }
    : modoDemoFallback
    ? { texto: "Datos de ejemplo", clase: "border-amber-200 bg-amber-50 text-amber-900" }
    : estadoRealtime === "conectado"
    ? { texto: "En vivo", clase: "border-emerald-200 bg-emerald-50 text-emerald-800" }
    : estadoRealtime === "desconectado"
    ? { texto: "Sin actualización en vivo", clase: "border-amber-200 bg-amber-50 text-amber-900" }
    : { texto: "Conectando…", clase: "border-slate-200 bg-white text-slate-700" };

  const puedeAprobarDestacado = ticketDestacado
    ? puedeTransicionar(ticketDestacado.estado, "aprobado")
    : false;

  const indiceEstadoDestacado = ticketDestacado
    ? PASOS_SEGUIMIENTO.indexOf(
        ticketDestacado.estado as (typeof PASOS_SEGUIMIENTO)[number]
      )
    : -1;

  const verifDestacado = ticketDestacado ? estadoVerificacion(ticketDestacado) : null;
  const evDestacado = ticketDestacado
    ? evaluacionesTemporales.get(ticketDestacado.id) ?? null
    : null;

  if (!autorizado && !errorCarga && !modoDemoFallback) {
    return <PantallaCargando texto="Verificando sesión municipal…" />;
  }

  const botonCerrarSesion = (
    <button
      type="button"
      onClick={handleCerrarSesion}
      className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-line-strong bg-white px-3 text-sm font-semibold text-slate-800 transition hover:bg-slate-50 lg:w-full lg:border-slate-700 lg:bg-transparent lg:text-slate-200 lg:hover:bg-slate-800"
    >
      <LogOut className="h-4 w-4" aria-hidden="true" />
      Cerrar sesión
    </button>
  );

  return (
    <div className="flex min-h-screen bg-surface-muted text-ink">
      <aside className="hidden w-60 shrink-0 flex-col justify-between bg-navy text-white lg:flex">
        <div className="flex flex-1 flex-col p-5">
          <Link href="/dashboard" className="flex min-h-11 items-center gap-2 text-base font-bold tracking-tight">
            <span className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-600 bg-slate-800">
              <Shield className="h-4 w-4 text-white" aria-hidden="true" />
            </span>
            GuardaRed
            <span className="text-sm font-medium text-slate-300">· Municipio</span>
          </Link>

          <nav aria-label="Panel municipal" className="mt-7 space-y-1 text-sm">
            <span
              aria-current="page"
              className="flex min-h-11 items-center gap-2.5 rounded-xl bg-brand px-3 font-semibold text-white"
            >
              <LayoutGrid className="h-4 w-4" aria-hidden="true" />
              Vista comunal
            </span>
            {ticketDestacado && (
              <>
                <Link
                  href={`/ticket/${ticketDestacado.id}`}
                  className="flex min-h-11 items-center gap-2.5 rounded-xl px-3 text-slate-300 transition hover:bg-slate-800 hover:text-white"
                >
                  <FileText className="h-4 w-4" aria-hidden="true" />
                  Página pública del #{ticketDestacado.id}
                </Link>
                <button
                  type="button"
                  onClick={() => setMostrarQrModal(true)}
                  className="flex min-h-11 w-full items-center gap-2.5 rounded-xl px-3 text-left text-slate-300 transition hover:bg-slate-800 hover:text-white"
                >
                  <QrCode className="h-4 w-4 text-lima" aria-hidden="true" />
                  QR en vivo del #{ticketDestacado.id}
                </button>
              </>
            )}
          </nav>

          <div className="mt-auto space-y-3 pt-8">
            <p className="flex items-center gap-2 text-xs text-slate-300">
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${
                  estadoRealtime === "conectado" && !errorCarga ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {estadoConexionTexto}
            </p>
            {botonCerrarSesion}
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="mx-auto w-full max-w-[1360px] flex-1 space-y-4 p-4 sm:p-6">
          <div className="flex items-center justify-between gap-2 lg:hidden">
            <span className="flex items-center gap-2 text-base font-bold tracking-tight">
              <span className="flex h-7 w-7 items-center justify-center rounded-md bg-navy">
                <Shield className="h-4 w-4 text-white" aria-hidden="true" />
              </span>
              GuardaRed
            </span>
            {botonCerrarSesion}
          </div>

          <header className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                Panel municipal
              </h1>
              <p className="text-sm text-slate-600">
                Reportes de ramas en riesgo en tu comuna. Nada se despacha sin tu aprobación.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                aria-pressed={escenarioTemporal.activo}
                onClick={toggleTemporalRapido}
                className={`inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3.5 py-1 text-xs font-semibold transition ${
                  escenarioTemporal.activo
                    ? "border-red-600 bg-riesgo-critico text-white shadow-xs hover:bg-red-700"
                    : "border-navy bg-navy text-white shadow-xs hover:bg-slate-800"
                }`}
              >
                <CloudLightning className="h-3.5 w-3.5" aria-hidden="true" />
                {escenarioTemporal.activo
                  ? `Temporal ${escenarioTemporal.rafagaKmh} km/h · Salir`
                  : "Simular temporal"}
              </button>
              <span
                role="status"
                className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${badgeHeader.clase}`}
              >
                {badgeHeader.texto}
              </span>
            </div>
          </header>

          {errorCarga && (
            <section
              role="alert"
              className="flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{errorCarga}</span>
            </section>
          )}

          {criticosPorAprobar.length > 0 && (
            <button
              type="button"
              onClick={() => seleccionar(criticosPorAprobar[0], true)}
              className="flex w-full items-center gap-3 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-left transition hover:bg-red-100"
            >
              <AlertTriangle className="h-5 w-5 shrink-0 text-riesgo-critico" aria-hidden="true" />
              <span className="flex-1">
                <span className="block text-sm font-bold text-red-900">
                  {criticosPorAprobar.length === 1
                    ? `El ticket #${criticosPorAprobar[0].id} es crítico y espera tu aprobación`
                    : `${criticosPorAprobar.length} tickets críticos esperan tu aprobación`}
                </span>
                <span className="block text-xs text-red-800">
                  Riesgo calculado con el video del vecino y el pronóstico de viento y lluvia a 72 h.
                </span>
              </span>
              <span className="inline-flex items-center gap-1 text-sm font-semibold text-red-900">
                Revisar <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </span>
            </button>
          )}

          <section aria-label="Resumen" className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            {[
              { valor: kpis.porAprobar, texto: "Por aprobar" },
              { valor: kpis.enTerreno, texto: "En terreno" },
              { valor: kpis.cerrados, texto: "Cerrados" },
              { valor: kpis.oficios, texto: "Oficios emitidos" },
              { valor: tiempoPromedioResolucion, texto: "Tiempo medio de resolución" },
            ].map((k) => (
              <div key={k.texto} className="rounded-2xl border border-slate-200 bg-white px-4 py-3">
                <p className="text-xl font-bold text-slate-900">{cargando ? "—" : k.valor}</p>
                <p className="text-xs text-slate-600">{k.texto}</p>
              </div>
            ))}
          </section>

          <section className="grid grid-cols-1 items-start gap-4 xl:grid-cols-12">
            <div className="flex flex-col gap-4 xl:col-span-7">
              {mapaExpandido && (
                <div
                  aria-hidden="true"
                  onClick={() => setMapaExpandido(false)}
                  className="fixed inset-0 z-30 bg-navy/75 backdrop-blur-xs"
                />
              )}

              <div
                ref={mapaCardRef}
                className={
                  mapaExpandido
                    ? "fixed inset-3 z-40 flex flex-col overflow-hidden rounded-2xl border border-slate-700 bg-navy p-4 text-white shadow-2xl sm:inset-5"
                    : ""
                }
              >
                <Card
                  as="section"
                  aria-labelledby="titulo-mapa"
                  className={
                    mapaExpandido
                      ? "flex h-full flex-col gap-3 border-0 bg-transparent p-0 text-white shadow-none"
                      : "space-y-3"
                  }
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h2
                        id="titulo-mapa"
                        className={`text-sm font-bold ${
                          mapaExpandido ? "text-white" : "text-slate-900"
                        }`}
                      >
                        {mapaExpandido
                          ? "Sala de Crisis · Mapa comunal en vivo"
                          : "Mapa comunal"}
                      </h2>
                      <p
                        className={`text-xs ${
                          mapaExpandido ? "text-slate-300" : "text-slate-600"
                        }`}
                      >
                        {escenarioTemporal.activo
                          ? "Radar de temporal activo · toca cualquier punto para inspeccionar el riesgo."
                          : "Toca un punto para ver su detalle o simula un frente de 72 h."}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setVerTodos((n) => n + 1)}
                        className={`inline-flex min-h-9 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold transition ${
                          mapaExpandido
                            ? "border-slate-600 bg-slate-800 text-slate-100 hover:bg-slate-700"
                            : "border-line-strong bg-white text-slate-800 hover:bg-slate-50"
                        }`}
                      >
                        <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Ver todos
                      </button>
                      <button
                        type="button"
                        aria-pressed={mapaExpandido}
                        onClick={() => setMapaExpandido((v) => !v)}
                        className={`inline-flex min-h-9 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold transition ${
                          mapaExpandido
                            ? "border-amber-400/50 bg-amber-400 text-slate-950 hover:bg-amber-300"
                            : "border-navy bg-navy text-white hover:bg-slate-800"
                        }`}
                      >
                        {mapaExpandido ? (
                          <>
                            <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Salir de Sala de Crisis
                          </>
                        ) : (
                          <>
                            <Expand className="h-3.5 w-3.5" aria-hidden="true" />
                            Sala de Crisis
                          </>
                        )}
                      </button>
                    </div>
                  </div>

                  <SimuladorTemporalBar
                    escenario={escenarioTemporal}
                    resumen={resumenSimulacion}
                    onChange={handleCambioEscenario}
                    reproduciendo={reproduciendoFrente}
                    pasoFrenteIdx={pasoFrenteIdx}
                    onTogglePlay72h={iniciarOAlternarPlay72h}
                    rutaActiva={rutaActiva}
                    ruta={rutaPreventiva}
                    onToggleRuta={() => setRutaActiva((v) => !v)}
                    onSelectTicketRuta={(t) => {
                      seleccionar(t, true);
                      if (mapaExpandido) setMapaExpandido(false);
                    }}
                    onFocoNuevoCritico={
                      ticketNuevoCriticoDemo
                        ? () => {
                            seleccionar(ticketNuevoCriticoDemo, true);
                            if (mapaExpandido) setMapaExpandido(false);
                          }
                        : undefined
                    }
                    onFocoProtegido={
                      ticketProtegidoDemo
                        ? () => {
                            seleccionar(ticketProtegidoDemo, true);
                            if (mapaExpandido) setMapaExpandido(false);
                          }
                        : undefined
                    }
                  />

                  <div
                    className={`relative w-full overflow-hidden rounded-xl border ${
                      mapaExpandido
                        ? "min-h-0 flex-1 border-slate-700"
                        : "h-72 border-slate-200 sm:h-[420px]"
                    }`}
                  >
                    <MapaComunal
                      tickets={tickets}
                      ticketActivo={ticketDestacado}
                      onSelectTicket={(t) => seleccionar(t, false)}
                      enfoque={enfoque}
                      verTodos={verTodos}
                      simulacionActiva={escenarioTemporal.activo}
                      evaluaciones={evaluacionesTemporales}
                      rutaActiva={rutaActiva}
                      ruta={rutaPreventiva}
                      expandido={mapaExpandido}
                    />
                    {escenarioTemporal.activo && (
                      <div
                        aria-live="polite"
                        className="pointer-events-none absolute top-3 right-3 z-[400] inline-flex items-center gap-1.5 rounded-full bg-navy/90 px-3 py-1 text-2xs font-bold tracking-wide text-white shadow-md ring-1 ring-red-400/50 backdrop-blur-xs"
                      >
                        <span
                          aria-hidden="true"
                          className={`h-2 w-2 rounded-full ${
                            reproduciendoFrente
                              ? "animate-pulse bg-amber-400"
                              : "bg-red-400"
                          }`}
                        />
                        RADAR TEMPORAL · {escenarioTemporal.rafagaKmh} km/h ·{" "}
                        {escenarioTemporal.lluviaMm} mm
                      </div>
                    )}
                    {rutaActiva && rutaPreventiva.paradas.length >= 2 && (
                      <div className="pointer-events-none absolute bottom-3 left-3 z-[400] inline-flex items-center gap-1.5 rounded-full bg-navy/90 px-3 py-1 text-2xs font-bold text-sky-200 shadow-md ring-1 ring-sky-400/50 backdrop-blur-xs">
                        RUTA ÓPTIMA · {rutaPreventiva.paradas.length} paradas ·{" "}
                        {rutaPreventiva.distanciaTotalKm.toFixed(1).replace(".", ",")} km
                      </div>
                    )}
                  </div>

                  <ul
                    aria-label="Leyenda"
                    className={`flex flex-wrap items-center gap-4 text-xs ${
                      mapaExpandido ? "text-slate-300" : "text-slate-600"
                    }`}
                  >
                    {[
                      ["bg-riesgo-critico", "Crítico"],
                      ["bg-riesgo-medio", "Medio"],
                      ["bg-riesgo-bajo", "Bajo"],
                      ["bg-riesgo-pendiente", "Sin evaluar"],
                    ].map(([clase, texto]) => (
                      <li key={texto} className="flex items-center gap-1.5">
                        <span
                          aria-hidden="true"
                          className={`h-2.5 w-2.5 rounded-full ring-1 ring-slate-900/40 ${clase}`}
                        />
                        {texto}
                      </li>
                    ))}
                    {escenarioTemporal.activo && (
                      <li
                        className={`flex items-center gap-1.5 font-semibold ${
                          mapaExpandido ? "text-emerald-300" : "text-emerald-800"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-emerald-600 text-[9px] font-bold text-white ring-1 ring-emerald-900/30"
                        >
                          ✓
                        </span>
                        Protegido por poda previa
                      </li>
                    )}
                    {rutaActiva && rutaPreventiva.paradas.length >= 2 && (
                      <li
                        className={`flex items-center gap-1.5 font-semibold ${
                          mapaExpandido ? "text-sky-300" : "text-brand"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className={`inline-block h-1 w-4 rounded-full ${
                            escenarioTemporal.activo ? "bg-sky-400" : "bg-brand"
                          }`}
                        />
                        Ruta preventiva (1 → {rutaPreventiva.paradas.length})
                      </li>
                    )}
                  </ul>
                </Card>
              </div>

              <Card as="section" aria-labelledby="titulo-lista" className="p-0">
                <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-4 pb-2">
                  <div className="flex items-center gap-2">
                    <h2 id="titulo-lista" className="text-sm font-bold text-slate-900">
                      Tickets por urgencia
                    </h2>
                    {escenarioTemporal.activo && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-0.5 text-2xs font-bold text-red-800">
                        <CloudLightning className="h-3 w-3" aria-hidden="true" />
                        Temporal {escenarioTemporal.rafagaKmh} km/h
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-600">{tickets.length} en total</span>
                </div>
                {cargando ? (
                  <p role="status" className="px-5 pb-4 text-sm text-slate-600">
                    Cargando tickets…
                  </p>
                ) : ticketsOrdenados.length === 0 ? (
                  <p className="px-5 pb-4 text-sm text-slate-600">
                    Aún no hay reportes en tu comuna.
                  </p>
                ) : (
                  <ul className="max-h-72 divide-y divide-slate-100 overflow-y-auto border-t border-slate-100">
                    {ticketsOrdenados.map((t) => {
                      const activo = ticketDestacado?.id === t.id;
                      const espera = t.estado === "analizado";
                      const terminado = t.estado === "cerrado" || t.estado === "descartado";
                      const ev = escenarioTemporal.activo
                        ? evaluacionesTemporales.get(t.id)
                        : undefined;
                      const nivelLista =
                        escenarioTemporal.activo && ev ? ev.nivelSimulado : t.riesgo;
                      const ordenParada = ordenRutaPorTicket.get(t.id);
                      return (
                        <li key={t.id}>
                          <button
                            type="button"
                            aria-pressed={activo}
                            onClick={() => seleccionar(t, true)}
                            className={`flex min-h-12 w-full items-center gap-3 px-5 py-2.5 text-left transition ${
                              activo
                                ? "bg-blue-50"
                                : terminado
                                  ? "bg-slate-50 hover:bg-slate-100"
                                  : "hover:bg-slate-50"
                            }`}
                          >
                            {escenarioTemporal.activo && ev?.protegidoPorPoda ? (
                              <span className="inline-flex w-28 items-center justify-center gap-1 rounded-full bg-emerald-700 px-2.5 py-0.5 text-xs font-semibold text-white">
                                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                                Protegido
                              </span>
                            ) : (
                              <RiskBadge nivel={nivelLista} className="w-28 justify-center" />
                            )}
                            <span className="min-w-0 flex-1">
                              <span className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                                {ordenParada && (
                                  <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand text-2xs font-extrabold text-white">
                                    {ordenParada}
                                  </span>
                                )}
                                <span className="truncate">
                                  #{t.id} · {t.direccion ?? `${t.lat.toFixed(4)}, ${t.lng.toFixed(4)}`}
                                </span>
                                {escenarioTemporal.activo && ev?.nuevoCritico && (
                                  <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full bg-red-100 px-2 py-0.5 text-2xs font-bold text-red-800">
                                    <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                                    Sube a crítico
                                  </span>
                                )}
                                {escenarioTemporal.activo &&
                                  ev?.escalo &&
                                  !ev.nuevoCritico && (
                                    <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full bg-amber-100 px-2 py-0.5 text-2xs font-bold text-amber-900">
                                      <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                                      Escala
                                    </span>
                                  )}
                              </span>
                              <span
                                className={`block text-xs ${
                                  escenarioTemporal.activo && ev?.protegidoPorPoda
                                    ? "font-semibold text-emerald-700"
                                    : espera
                                      ? "font-semibold text-brand"
                                      : "text-slate-600"
                                }`}
                              >
                                {escenarioTemporal.activo && ev?.protegidoPorPoda
                                  ? "Corte evitado · podado antes del temporal"
                                  : etiquetaSituacion(t)}
                              </span>
                            </span>
                            <ChevronRight
                              className={`h-4 w-4 shrink-0 ${activo ? "text-brand" : "text-slate-500"}`}
                              aria-hidden="true"
                            />
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </Card>
            </div>

            <div className="flex flex-col gap-4 xl:col-span-5">
              <Card as="section" aria-labelledby="titulo-detalle" className="space-y-3.5">
                <div className="flex items-start justify-between gap-2">
                  <h2 id="titulo-detalle" className="text-base font-bold text-slate-900">
                    {ticketDestacado
                      ? `Ticket #${ticketDestacado.id} · ${etiquetaSituacion(ticketDestacado)}`
                      : "Sin ticket seleccionado"}
                  </h2>
                  {ticketDestacado &&
                    (escenarioTemporal.activo && evDestacado?.protegidoPorPoda ? (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-700 px-2.5 py-0.5 text-xs font-semibold text-white">
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        Protegido
                      </span>
                    ) : (
                      <RiskBadge
                        nivel={
                          escenarioTemporal.activo && evDestacado
                            ? evDestacado.nivelSimulado
                            : ticketDestacado.riesgo
                        }
                      />
                    ))}
                </div>

                {ticketDestacado ? (
                  <>
                    {escenarioTemporal.activo && evDestacado?.protegidoPorPoda && (
                      <p
                        role="status"
                        className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs text-emerald-900"
                      >
                        <ShieldCheck
                          className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700"
                          aria-hidden="true"
                        />
                        <span>
                          <strong className="font-bold">Corte evitado ante este temporal:</strong>{" "}
                          con {escenarioTemporal.rafagaKmh} km/h habría alcanzado índice{" "}
                          {evDestacado.indiceSimulado !== null
                            ? formatearDecimalCl(evDestacado.indiceSimulado)
                            : "crítico"}
                          , pero ya fue podado y verificado.
                        </span>
                      </p>
                    )}

                    {escenarioTemporal.activo && evDestacado?.nuevoCritico && (
                      <p
                        role="status"
                        className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-900"
                      >
                        <AlertTriangle
                          className="mt-0.5 h-4 w-4 shrink-0 text-riesgo-critico"
                          aria-hidden="true"
                        />
                        <span>
                          <strong className="font-bold">Escala a crítico en este temporal:</strong>{" "}
                          índice pasa a{" "}
                          {evDestacado.indiceSimulado !== null
                            ? formatearDecimalCl(evDestacado.indiceSimulado)
                            : "≥ 1,00"}{" "}
                          (×{formatearDecimalCl(resumenSimulacion.multiplicador)} con{" "}
                          {escenarioTemporal.rafagaKmh} km/h).
                        </span>
                      </p>
                    )}
                    {errorAprobar && (
                      <p
                        role="alert"
                        className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm font-medium text-red-800"
                      >
                        {errorAprobar}
                      </p>
                    )}

                    {avisoAnalisis && (
                      <p
                        role="status"
                        className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-800"
                      >
                        {avisoAnalisis}
                      </p>
                    )}

                    {puedeAprobarDestacado ? (
                      <Button
                        className="w-full"
                        disabled={aprobandoId === ticketDestacado.id}
                        onClick={() => handleAprobarDespacho(ticketDestacado.id)}
                      >
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        {aprobandoId === ticketDestacado.id
                          ? "Aprobando despacho…"
                          : "Aprobar despacho"}
                      </Button>
                    ) : ticketDestacado.estado === "recibido" ? (
                      <Button
                        variant="secondary"
                        className="w-full"
                        disabled={reintentandoAnalisisId === ticketDestacado.id}
                        onClick={() => handleReintentarAnalisis(ticketDestacado.id)}
                      >
                        <RefreshCw
                          className={`h-4 w-4 ${
                            reintentandoAnalisisId === ticketDestacado.id ? "animate-spin" : ""
                          }`}
                          aria-hidden="true"
                        />
                        {reintentandoAnalisisId === ticketDestacado.id
                          ? "Reintentando análisis…"
                          : "Reintentar análisis"}
                      </Button>
                    ) : null}

                    {ticketDestacado.estado === "despachado" &&
                      verifDestacado !== "sin_foto" && (
                        <p
                          role="status"
                          className={`rounded-xl border px-3 py-2 text-sm ${
                            verifDestacado === "rechazada"
                              ? "border-red-200 bg-red-50 text-red-800"
                              : "border-amber-200 bg-amber-50 text-amber-900"
                          }`}
                        >
                          <span className="font-semibold">{TEXTO_VERIFICACION[verifDestacado!]}.</span>{" "}
                          {verifDestacado === "rechazada"
                            ? ticketDestacado.verificacion?.descripcion
                            : "Se cierra solo cuando se confirme el despeje."}
                        </p>
                      )}

                    {ticketDestacado.foto_antes_url &&
                    ticketDestacado.foto_despues_url ? (
                      <ComparadorAntesDespues
                        key={ticketDestacado.id}
                        ticketId={ticketDestacado.id}
                        fotoAntesUrl={ticketDestacado.foto_antes_url}
                        fotoDespuesUrl={ticketDestacado.foto_despues_url}
                        estadoVerificacion={verifDestacado}
                        confianzaVerificacion={
                          ticketDestacado.verificacion?.confianza ?? null
                        }
                        alturaClase="h-52 sm:h-60"
                      />
                    ) : (
                      (ticketDestacado.foto_antes_url ||
                        ticketDestacado.foto_despues_url) && (
                        <div className="grid grid-cols-2 gap-2">
                          {ticketDestacado.foto_antes_url && (
                            <figure className="col-span-2">
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={ticketDestacado.foto_antes_url}
                                alt={`Foto del reporte #${ticketDestacado.id}, antes de la poda`}
                                className="h-40 w-full rounded-xl border border-slate-200 bg-slate-100 object-cover"
                              />
                              <figcaption className="mt-1 text-xs text-slate-600">
                                Antes
                              </figcaption>
                            </figure>
                          )}
                          {ticketDestacado.foto_despues_url && (
                            <figure className="col-span-2">
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={ticketDestacado.foto_despues_url}
                                alt={`Foto del ticket #${ticketDestacado.id} después de la poda`}
                                className="h-40 w-full rounded-xl border border-slate-200 bg-slate-100 object-cover"
                              />
                              <figcaption className="mt-1 text-xs text-slate-600">
                                Después{" "}
                                {verifDestacado === "verificada"
                                  ? "· verificada"
                                  : "· en revisión"}
                              </figcaption>
                            </figure>
                          )}
                        </div>
                      )
                    )}

                    <p className="text-sm text-slate-700">
                      {ticketDestacado.direccion ??
                        `${ticketDestacado.lat.toFixed(4)}, ${ticketDestacado.lng.toFixed(4)}`}
                    </p>

                    <MedidorRiesgoIA
                      ticket={ticketDestacado}
                      evaluacion={evDestacado}
                      escenario={escenarioTemporal}
                    />

                    <dl className="grid grid-cols-2 gap-2.5 rounded-xl bg-slate-50 p-3 text-sm">
                      <div className="space-y-0.5">
                        <dt className="flex items-center gap-1 text-xs font-semibold text-slate-600">
                          <ScanSearch className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
                          Análisis del video
                        </dt>
                        <dd className="font-semibold text-slate-900">
                          {ticketDestacado.analisis
                            ? `${ETIQUETA_CONTACTO[ticketDestacado.analisis.contacto]} (${Math.round(
                                ticketDestacado.analisis.confianza * 100
                              )}%)`
                            : "Pendiente"}
                        </dd>
                        {ticketDestacado.analisis && (
                          <dd className="text-xs text-slate-600">
                            {ETIQUETA_LINEA[ticketDestacado.analisis.tipo_linea]}
                          </dd>
                        )}
                      </div>
                      <div className="space-y-0.5">
                        <dt className="flex items-center gap-1 text-xs font-semibold text-slate-600">
                          <Wind className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
                          Pronóstico 72 h
                        </dt>
                        <dd className="font-semibold text-slate-900">
                          {ticketDestacado.clima?.rafaga_max_kmh != null
                            ? `Ráfaga ${Math.round(ticketDestacado.clima.rafaga_max_kmh)} km/h`
                            : "—"}
                        </dd>
                        <dd className="text-xs text-slate-600">
                          {ticketDestacado.jurisdiccion === "municipal"
                            ? "Le toca al municipio"
                            : ticketDestacado.jurisdiccion === "electrica"
                            ? "Le toca a la eléctrica"
                            : "Responsable por definir"}
                        </dd>
                      </div>
                    </dl>

                    {ticketDestacado.analisis?.descripcion && (
                      <p className="text-sm leading-relaxed text-slate-700">
                        {ticketDestacado.analisis.descripcion}
                      </p>
                    )}

                    <div
                      className={
                        ticketDestacado.oficio_url
                          ? "grid grid-cols-1 gap-2 sm:grid-cols-2"
                          : ""
                      }
                    >
                      {ticketDestacado.oficio_url && (
                        <a
                          href={ticketDestacado.oficio_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className={clasesBoton("secondary", "w-full")}
                        >
                          <Download className="h-4 w-4" aria-hidden="true" />
                          Oficio (PDF)
                        </a>
                      )}
                      <Button
                        variant="secondary"
                        className="w-full"
                        onClick={() => setMostrarQrModal(true)}
                      >
                        <QrCode className="h-4 w-4 text-brand" aria-hidden="true" />
                        QR en vivo
                      </Button>
                    </div>

                    {(ticketDestacado.estado === "aprobado" ||
                      llamadaActivaTicketId === ticketDestacado.id) && (
                      <LlamadaAgenteButton
                        ticketId={ticketDestacado.id}
                        apiUrl={API_URL}
                        onEstadoChange={(activa) =>
                          setLlamadaActivaTicketId(activa ? ticketDestacado.id : null)
                        }
                      />
                    )}

                    {ticketDestacado.estado === "aprobado" && (
                      <div className="space-y-2">
                        <Button
                          variant="secondary"
                          className="w-full"
                          disabled={llamandoId === ticketDestacado.id}
                          onClick={() => handleReintentarLlamada(ticketDestacado.id)}
                        >
                          <PhoneCall className="h-4 w-4 text-brand" aria-hidden="true" />
                          {llamandoId === ticketDestacado.id
                            ? "Reintentando llamada…"
                            : "Reintentar llamada"}
                        </Button>

                        {resultadoLlamada &&
                          resultadoLlamada.ticketId === ticketDestacado.id && (
                            <p
                              role={resultadoLlamada.tipo === "error" ? "alert" : "status"}
                              className={`rounded-xl border px-3 py-2 text-sm font-medium ${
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
                  <p className="text-sm text-slate-600">
                    Elige un ticket de la lista o del mapa para ver su evidencia y aprobar su despacho.
                  </p>
                )}
              </Card>

              <Card as="section" aria-labelledby="titulo-progreso">
                <h2 id="titulo-progreso" className="text-sm font-bold text-slate-900">
                  Progreso del ticket
                </h2>

                {ticketDestacado ? (
                  ticketDestacado.estado === "descartado" ? (
                    <div className="mt-3.5 space-y-1 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-900">
                      <p className="font-bold">{ETIQUETA_ESTADO.descartado}</p>
                      <p>Recibido el {formatearFechaHoraSantiago(ticketDestacado.created_at)}</p>
                      <p>Última actualización: {formatearFechaHoraSantiago(ticketDestacado.updated_at)}</p>
                    </div>
                  ) : (
                    <ol className="mt-3.5 space-y-2">
                      {PASOS_SEGUIMIENTO.map((paso: EstadoTicket, idx: number) => {
                        const completado = idx <= indiceEstadoDestacado;
                        const esActual = idx === indiceEstadoDestacado;
                        const marcaTiempo =
                          paso === "recibido"
                            ? formatearFechaHoraSantiago(ticketDestacado.created_at)
                            : esActual
                            ? formatearFechaHoraSantiago(ticketDestacado.updated_at)
                            : null;

                        return (
                          <li
                            key={paso}
                            aria-current={esActual ? "step" : undefined}
                            className={`flex items-start gap-2.5 rounded-xl border p-3 ${
                              esActual ? "border-blue-200 bg-blue-50/60" : "border-slate-200 bg-white"
                            }`}
                          >
                            <span className="sr-only">{completado ? "Completado:" : "Pendiente:"}</span>
                            {completado ? (
                              <CheckCircle2
                                className={`mt-0.5 h-4 w-4 shrink-0 ${esActual ? "text-brand" : "text-emerald-700"}`}
                                aria-hidden="true"
                              />
                            ) : (
                              <Clock className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                            )}
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center justify-between gap-1">
                                <p className={`text-sm font-semibold ${completado ? "text-slate-900" : "text-slate-600"}`}>
                                  {ETIQUETA_ESTADO[paso]}
                                </p>
                                {marcaTiempo && (
                                  <span className="text-xs text-slate-600">{marcaTiempo}</span>
                                )}
                              </div>
                              {completado && (
                                <p className="mt-0.5 text-xs text-slate-600">
                                  {describirPasoFlujo(paso, ticketDestacado)}
                                </p>
                              )}
                            </div>
                          </li>
                        );
                      })}
                    </ol>
                  )
                ) : (
                  <p className="mt-3 text-sm text-slate-600">Sin eventos registrados todavía.</p>
                )}
              </Card>
            </div>
          </section>

          <footer className="flex items-center justify-between pt-2 text-xs text-slate-600 lg:hidden">
            <span>GuardaRed · Panel municipal</span>
            <span>{estadoConexionTexto}</span>
          </footer>
        </main>
      </div>

      {ticketDestacado && (
        <ModalQrTicket
          abierto={mostrarQrModal}
          onCerrar={() => setMostrarQrModal(false)}
          ticket={ticketDestacado}
        />
      )}
    </div>
  );
}
