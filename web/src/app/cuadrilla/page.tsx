"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  MapPin,
  Navigation,
  Camera,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Upload,
  ExternalLink,
  Clock,
  Hourglass,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { Button, PantallaCargando, RiskBadge, clasesBoton } from "@/components/ui";
import { estadoVerificacion } from "@/lib/verificacion";
import { getSupabaseClient } from "@/lib/supabase";
import {
  ETIQUETA_ESTADO,
  type EstadoTicket,
  type Ticket,
} from "@/contracts/typescript/contrato";
import { fetchUserRole, getRouteForRole } from "@/lib/auth";

type TicketPublicoCuadrilla = Omit<Ticket, "reporter_phone">;

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const COLUMNAS_BASE =
  "id, estado, riesgo, jurisdiccion, empresa_id, direccion, lat, lng, foto_antes_url, foto_despues_url, analisis, oficio_url, created_at, updated_at";
// `verificacion` llega con la migración 005; si aún no se aplicó, se reintenta sin ella.
const COLUMNAS_CUADRILLA = `${COLUMNAS_BASE}, verificacion`;

/** Pendientes primero (por aceptar, en terreno) y las cerradas al final. */
const ORDEN_ESTADO_CUADRILLA: Partial<Record<EstadoTicket, number>> = {
  despachado: 0,
  aprobado: 1,
  cerrado: 2,
};
function ordenarOrdenes<T extends { estado: EstadoTicket; updated_at: string }>(lista: T[]): T[] {
  return [...lista].sort(
    (a, b) =>
      (ORDEN_ESTADO_CUADRILLA[a.estado] ?? 3) - (ORDEN_ESTADO_CUADRILLA[b.estado] ?? 3) ||
      new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
  );
}

function extraerMensajeError(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const msgs = detail
        .map((d) =>
          d && typeof d === "object" && "msg" in d
            ? String((d as { msg: unknown }).msg)
            : null
        )
        .filter(Boolean);
      if (msgs.length > 0) return msgs.join(" · ");
    }
  }
  return `Error ${status} al subir la foto del después`;
}

export default function VistaCuadrillaPage() {
  const router = useRouter();
  const params = useParams<{ id?: string }>();
  const [autorizado, setAutorizado] = useState(false);
  const rawOrdenId = Array.isArray(params?.id) ? params.id[0] : params?.id;
  const ordenIdDesdeRuta = rawOrdenId ? Number(rawOrdenId) : null;
  const tieneIdEnRuta = Boolean(rawOrdenId);

  // TODO(#18): Filtrar por empresa_id del perfil autenticado cuando exista sesión/RLS
  const [ordenes, setOrdenes] = useState<TicketPublicoCuadrilla[]>([]);
  const [ordenActivaId, setOrdenActivaId] = useState<number | null>(null);
  const [ordenSolicitadaNoDisponible, setOrdenSolicitadaNoDisponible] =
    useState(false);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);

  const formRef = useRef<HTMLFormElement | null>(null);
  const [archivoFoto, setArchivoFoto] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [enviandoCierre, setEnviandoCierre] = useState(false);
  const [errorCierre, setErrorCierre] = useState<string | null>(null);
  const [mensajeExito, setMensajeExito] = useState<string | null>(null);
  const [aceptandoOrden, setAceptandoOrden] = useState(false);
  const [errorAceptar, setErrorAceptar] = useState<string | null>(null);

  useEffect(() => {
    let montado = true;
    let channel: ReturnType<
      ReturnType<typeof getSupabaseClient>["channel"]
    > | null = null;

    async function iniciar() {
      let supabase;
      try {
        supabase = getSupabaseClient();
      } catch (e) {
        if (!montado) return;
        setErrorCarga(
          e instanceof Error ? e.message : "Error de configuración de Supabase"
        );
        setCargando(false);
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

      if (role !== "jefe_cuadrilla" && role !== "operario_poda") {
        router.replace(getRouteForRole(role));
        return;
      }

      setAutorizado(true);

      channel = supabase
        .channel("cuadrilla-ordenes-realtime")
        .on(
          "postgres_changes",
          { event: "*", schema: "public", table: "tickets" },
          (payload) => {
            if (!montado) return;
            if (payload.eventType === "INSERT") {
              const raw = payload.new as Ticket;
              const { reporter_phone: _omit, ...nuevo } = raw;
              void _omit;
              if (["aprobado", "despachado", "cerrado"].includes(nuevo.estado)) {
                setOrdenes((prev) =>
                  prev.some((t) => t.id === nuevo.id) ? prev : [nuevo, ...prev]
                );
                setOrdenActivaId((prevId) => prevId ?? nuevo.id);
              }
            } else if (payload.eventType === "UPDATE") {
              const raw = payload.new as Ticket;
              const { reporter_phone: _omit, ...actualizado } = raw;
              void _omit;
              setOrdenes((prev) => {
                const existe = prev.some((t) => t.id === actualizado.id);
                if (
                  ["aprobado", "despachado", "cerrado"].includes(
                    actualizado.estado
                  )
                ) {
                  return existe
                    ? prev.map((t) =>
                        t.id === actualizado.id ? actualizado : t
                      )
                    : [actualizado, ...prev];
                }
                return prev.filter((t) => t.id !== actualizado.id);
              });
            }
          }
        )
        .subscribe();

      // Si la migración 005 (columna verificacion) aún no está aplicada, se reintenta sin ella.
      const consultar = (columnas: string) =>
        supabase
          .from("tickets")
          .select(columnas)
          .in("estado", ["aprobado", "despachado", "cerrado"])
          .order("updated_at", { ascending: false });
      let { data, error } = await consultar(COLUMNAS_CUADRILLA);
      if (error && error.message.includes("verificacion")) {
        ({ data, error } = await consultar(COLUMNAS_BASE));
      }

      if (!montado) return;

      if (error) {
        setErrorCarga(`No se pudieron cargar las órdenes: ${error.message}`);
        setCargando(false);
        return;
      }

      const lista = (data ?? []) as unknown as TicketPublicoCuadrilla[];
      setOrdenes(lista);

      const idValidoEnRuta =
        ordenIdDesdeRuta !== null &&
        Number.isInteger(ordenIdDesdeRuta) &&
        ordenIdDesdeRuta > 0;
      const ordenSolicitada = idValidoEnRuta
        ? lista.find((t) => t.id === ordenIdDesdeRuta)
        : undefined;

      if (tieneIdEnRuta && !ordenSolicitada) {
        setOrdenSolicitadaNoDisponible(true);
      } else {
        setOrdenSolicitadaNoDisponible(false);
      }

      const primeraPendiente = lista.find((t) => t.estado === "despachado");
      setOrdenActivaId(
        ordenSolicitada?.id ?? primeraPendiente?.id ?? lista[0]?.id ?? null
      );
      setCargando(false);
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
  }, [ordenIdDesdeRuta, tieneIdEnRuta, router]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const ordenActiva = useMemo(
    () => ordenes.find((o) => o.id === ordenActivaId) ?? ordenes[0] ?? null,
    [ordenes, ordenActivaId]
  );


  const handleSeleccionarFoto = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setErrorCierre(null);
    setMensajeExito(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setArchivoFoto(file);
    setPreviewUrl(file ? URL.createObjectURL(file) : null);
  };

  const handleSubirFotoDespues = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ordenActiva) return;
    if (!archivoFoto) {
      setErrorCierre(
        "Debes tomar o adjuntar una fotografía del trabajo realizado."
      );
      return;
    }

    setEnviandoCierre(true);
    setErrorCierre(null);
    setMensajeExito(null);

    try {
      const fd = new FormData();
      fd.append("file", archivoFoto);

      const {
        data: { session },
      } = await getSupabaseClient().auth.getSession();
      const headers: Record<string, string> = {};
      if (session?.access_token) {
        headers.Authorization = `Bearer ${session.access_token}`;
      }
      const res = await fetch(
        `${API_URL}/api/tickets/${ordenActiva.id}/foto-despues`,
        {
          method: "POST",
          headers,
          body: fd,
        }
      );

      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(extraerMensajeError(body, res.status));
      }

      const ticketActualizado = (await res.json()) as TicketPublicoCuadrilla;
      setOrdenes((prev) =>
        prev.map((o) => (o.id === ticketActualizado.id ? ticketActualizado : o))
      );
      setArchivoFoto(null);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
      formRef.current?.reset();
      setMensajeExito("Foto recibida. Te avisaremos aquí cuando se verifique.");
    } catch (err) {
      setErrorCierre(
        err instanceof Error ? err.message : "No se pudo subir la foto"
      );
    } finally {
      setEnviandoCierre(false);
    }
  };

  const handleAceptarOrden = async (ticketId: number) => {
    setAceptandoOrden(true);
    setErrorAceptar(null);
    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      try {
        const supabase = getSupabaseClient();
        const {
          data: { session },
        } = await supabase.auth.getSession();
        if (session?.access_token) {
          headers.Authorization = `Bearer ${session.access_token}`;
        }
      } catch {
        // Sin sesión configurada; el backend responderá 401/403
      }

      const res = await fetch(
        `${API_URL}/api/tickets/${ticketId}/aceptar-orden`,
        {
          method: "POST",
          headers,
          body: JSON.stringify({ aceptado: true }),
        }
      );

      if (!res.ok) {
        const body = await res.json().catch(() => null);
        if (res.status === 401 || res.status === 403) {
          throw new Error(
            "Inicia sesión como jefe de cuadrilla para aceptar esta orden."
          );
        }
        if (res.status === 409) {
          throw new Error(
            "Esta orden ya cambió de estado. Actualiza para ver el estado vigente."
          );
        }
        throw new Error(extraerMensajeError(body, res.status));
      }

      const ticketActualizado = (await res.json()) as TicketPublicoCuadrilla;
      setOrdenes((prev) =>
        prev.map((o) => (o.id === ticketActualizado.id ? ticketActualizado : o))
      );
    } catch (err) {
      setErrorAceptar(
        err instanceof Error ? err.message : "No se pudo aceptar la orden"
      );
    } finally {
      setAceptandoOrden(false);
    }
  };

  const elegirOrden = (id: number) => {
    setOrdenActivaId(id);
    setOrdenSolicitadaNoDisponible(false);
    setErrorCierre(null);
    setMensajeExito(null);
  };

  const googleMapsUrl = ordenActiva
    ? `https://www.google.com/maps/dir/?api=1&destination=${ordenActiva.lat},${ordenActiva.lng}`
    : "#";
  const wazeUrl = ordenActiva
    ? `https://waze.com/ul?ll=${ordenActiva.lat},${ordenActiva.lng}&navigate=yes`
    : "#";

  const ordenesOrdenadas = useMemo(() => ordenarOrdenes(ordenes), [ordenes]);

  const verificacionActiva = ordenActiva ? estadoVerificacion(ordenActiva) : null;
  const fotoYaEnviadaEnDespachado =
    ordenActiva?.estado === "despachado" &&
    Boolean(ordenActiva.foto_despues_url);

  if (!autorizado && !errorCarga) {
    return <PantallaCargando texto="Verificando sesión de cuadrilla…" />;
  }

  return (
    <div className="min-h-screen flex flex-col bg-surface-muted text-ink">
      <Navbar variant="dark" etiqueta="Cuadrilla" />

      <main className="mx-auto w-full max-w-md flex-1 space-y-4 px-4 py-5">
        {errorCarga && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs text-riesgo-critico"
          >
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{errorCarga}</span>
          </div>
        )}

        {!cargando && ordenSolicitadaNoDisponible && (
          <div
            role="status"
            className="flex items-start justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950"
          >
            <span>
              La orden #{rawOrdenId} no está disponible para cuadrilla en su
              estado actual.
            </span>
            <button
              type="button"
              onClick={() => setOrdenSolicitadaNoDisponible(false)}
              className="shrink-0 font-semibold underline"
            >
              Ocultar
            </button>
          </div>
        )}

        <section aria-label="Órdenes asignadas" className="space-y-2">
          <h1 className="text-sm font-bold text-slate-900">
            Órdenes asignadas ({ordenes.length})
          </h1>

          {cargando ? (
            <div
              role="status"
              aria-live="polite"
              className="rounded-xl border border-slate-200 bg-white p-4 text-center text-xs text-slate-500"
            >
              Cargando órdenes de trabajo...
            </div>
          ) : ordenes.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center space-y-2">
              <p className="text-sm font-bold text-slate-800">
                Sin órdenes despachadas por ahora
              </p>
              <p className="text-xs text-slate-600">
                Cuando la municipalidad apruebe y se despache un ticket,
                aparecerá aquí.
              </p>
            </div>
          ) : (
            <div
              role="tablist"
              aria-label="Órdenes asignadas"
              className="flex flex-wrap gap-2"
              onKeyDown={(e) => {
                if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key)) return;
                e.preventDefault();
                const i = ordenesOrdenadas.findIndex((o) => o.id === ordenActiva?.id);
                const n = ordenesOrdenadas.length;
                const j =
                  e.key === "Home" ? 0
                  : e.key === "End" ? n - 1
                  : e.key === "ArrowRight" ? (i + 1) % n
                  : (i - 1 + n) % n;
                const destino = ordenesOrdenadas[j];
                elegirOrden(destino.id);
                document.getElementById(`tab-orden-${destino.id}`)?.focus();
              }}
            >
              {ordenesOrdenadas.map((o) => {
                const activa = ordenActiva?.id === o.id;
                return (
                  <button
                    key={o.id}
                    id={`tab-orden-${o.id}`}
                    type="button"
                    role="tab"
                    aria-selected={activa}
                    aria-controls="panel-orden"
                    tabIndex={activa ? 0 : -1}
                    onClick={() => elegirOrden(o.id)}
                    className={`min-h-11 rounded-xl border px-3.5 py-2 text-left transition ${
                      activa
                        ? "border-brand bg-brand text-white shadow-xs"
                        : o.estado === "cerrado"
                        ? "border-slate-200 bg-slate-50 text-slate-700 hover:bg-white"
                        : "border-slate-300 bg-white text-slate-900 hover:bg-slate-50"
                    }`}
                  >
                    <p className="text-xs font-bold">Orden #{o.id}</p>
                    <p
                      className={`text-2xs ${
                        activa ? "text-blue-50" : "text-slate-600"
                      }`}
                    >
                      {o.estado === "despachado" && o.foto_despues_url
                        ? estadoVerificacion(o) === "rechazada"
                          ? "Foto rechazada"
                          : "Foto en verificación"
                        : ETIQUETA_ESTADO[o.estado]}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {ordenActiva && (
          <div
            id="panel-orden"
            role="tabpanel"
            aria-labelledby={`tab-orden-${ordenActiva.id}`}
            className="space-y-4"
          >
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-xs font-semibold text-brand">
                    Orden de trabajo #{ordenActiva.id}
                  </span>
                  <h2 className="mt-0.5 text-lg font-bold text-slate-900">
                    {ordenActiva.direccion ??
                      `${ordenActiva.lat.toFixed(4)}, ${ordenActiva.lng.toFixed(4)}`}
                  </h2>
                </div>

                <RiskBadge nivel={ordenActiva.riesgo} />
              </div>

              <div className="flex items-center gap-1.5 text-xs text-slate-600">
                <MapPin className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                <span>
                  GPS: {ordenActiva.lat.toFixed(5)}, {ordenActiva.lng.toFixed(5)}
                </span>
              </div>

              {ordenActiva.analisis?.descripcion && (
                <p className="rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-700">
                  {ordenActiva.analisis.descripcion}
                </p>
              )}

              <div className="grid grid-cols-2 gap-2.5 pt-1">
                <a
                  href={googleMapsUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={clasesBoton("primary")}
                >
                  <Navigation className="h-4 w-4" aria-hidden="true" />
                  Google Maps
                </a>
                <a
                  href={wazeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={clasesBoton("dark")}
                >
                  <ExternalLink className="h-4 w-4" aria-hidden="true" />
                  Abrir Waze
                </a>
              </div>

              {ordenActiva.foto_antes_url && (
                <div className="space-y-1.5 pt-1">
                  <p className="text-xs font-semibold text-slate-600">
                    Foto del reporte (antes)
                  </p>
                  <div className="h-44 overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={ordenActiva.foto_antes_url}
                      alt={`Fotografía inicial de la orden #${ordenActiva.id}`}
                      className="h-full w-full object-cover"
                    />
                  </div>
                </div>
              )}
            </section>

            {ordenActiva.estado === "aprobado" && (
              <section className="rounded-2xl border border-amber-200 bg-amber-50 p-5 space-y-3">
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 text-amber-950">
                    <Clock className="h-4 w-4 shrink-0 text-amber-700" />
                    <h3 className="text-sm font-bold">
                      Esperando confirmación del jefe de cuadrilla
                    </h3>
                  </div>
                  <p className="text-xs text-amber-900">
                    El despacho fue aprobado. Si la llamada de voz no se completó,
                    el jefe de cuadrilla puede aceptar la orden directamente aquí.
                  </p>
                </div>

                {errorAceptar && (
                  <p
                    role="alert"
                    className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-riesgo-critico"
                  >
                    {errorAceptar}
                  </p>
                )}

                <Button
                  className="w-full"
                  disabled={aceptandoOrden}
                  onClick={() => handleAceptarOrden(ordenActiva.id)}
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  {aceptandoOrden ? "Aceptando orden…" : "Aceptar orden"}
                </Button>
              </section>
            )}

            {ordenActiva.estado === "cerrado" && (
              <section className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5 space-y-3">
                <div className="flex items-center gap-2 text-emerald-800">
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                  <h3 className="text-sm font-bold">Orden cerrada · despeje verificado</h3>
                </div>
                <p className="text-xs text-emerald-800">
                  La foto del después confirmó el despeje. El vecino ya recibió el aviso y el oficio.
                </p>
                {ordenActiva.foto_despues_url && (
                  <div className="h-44 overflow-hidden rounded-xl border border-emerald-200 bg-white">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={ordenActiva.foto_despues_url}
                      alt={`Fotografía posterior de la orden #${ordenActiva.id}`}
                      className="h-full w-full object-cover"
                    />
                  </div>
                )}
              </section>
            )}

            {ordenActiva.estado === "despachado" && (
              <form
                ref={formRef}
                onSubmit={handleSubirFotoDespues}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4"
              >
                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Foto del después
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-600">
                    {verificacionActiva === "rechazada"
                      ? "La revisión no confirmó el despeje. Toma otra foto donde se vea el cable libre de ramas."
                      : fotoYaEnviadaEnDespachado
                      ? "Tu foto se está revisando. La orden se cierra sola cuando se confirme el despeje."
                      : "Cuando termines la poda, toma una foto donde se vea el cable despejado."}
                  </p>
                </div>

                {verificacionActiva === "rechazada" && (
                  <p
                    role="alert"
                    className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
                  >
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>
                      <span className="font-semibold">Foto rechazada.</span>{" "}
                      {ordenActiva.verificacion?.descripcion}
                    </span>
                  </p>
                )}

                {fotoYaEnviadaEnDespachado && ordenActiva.foto_despues_url && (
                  <div className="space-y-1.5">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        verificacionActiva === "rechazada"
                          ? "bg-red-100 text-red-800"
                          : "bg-amber-100 text-amber-900"
                      }`}
                    >
                      {verificacionActiva === "rechazada" ? (
                        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                      ) : (
                        <Hourglass className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      {verificacionActiva === "rechazada" ? "Foto rechazada" : "En verificación"}
                    </span>
                    <div className="h-44 overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={ordenActiva.foto_despues_url}
                        alt={`Foto del después enviada para la orden #${ordenActiva.id}`}
                        className="h-full w-full object-cover"
                      />
                    </div>
                  </div>
                )}

                <label
                  className={
                    archivoFoto
                      ? "flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-xl border border-line-strong bg-white px-4 text-sm font-semibold text-slate-800 transition hover:bg-slate-50"
                      : clasesBoton("primary", "w-full cursor-pointer py-3.5")
                  }
                >
                  <Camera className="h-5 w-5" aria-hidden="true" />
                  {archivoFoto
                    ? "Cambiar foto"
                    : fotoYaEnviadaEnDespachado
                    ? "Tomar otra foto del después"
                    : "Tomar foto del después"}
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    capture="environment"
                    onChange={handleSeleccionarFoto}
                    className="sr-only"
                  />
                </label>
                <p className="-mt-2 text-center text-xs text-slate-600">
                  {archivoFoto ? archivoFoto.name : "JPEG, PNG o WebP · máximo 10 MB"}
                </p>

                {previewUrl && (
                  <div className="h-44 overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={previewUrl}
                      alt="Vista previa de la foto del después"
                      className="h-full w-full object-cover"
                    />
                  </div>
                )}

                {errorCierre && (
                  <p
                    role="alert"
                    className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-riesgo-critico"
                  >
                    {errorCierre}
                  </p>
                )}

                {mensajeExito && (
                  <p
                    role="status"
                    className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800"
                  >
                    {mensajeExito}
                  </p>
                )}

                {archivoFoto && (
                  <Button
                    type="submit"
                    variant="whatsapp"
                    className="w-full py-3.5"
                    disabled={enviandoCierre}
                  >
                    <Upload className="h-4 w-4" aria-hidden="true" />
                    {enviandoCierre ? "Enviando foto…" : "Enviar foto para cerrar la orden"}
                  </Button>
                )}
              </form>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
