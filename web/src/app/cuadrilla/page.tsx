"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  MapPin,
  Navigation,
  Camera,
  CheckCircle2,
  AlertCircle,
  ArrowLeft,
  Wrench,
  Upload,
  ExternalLink,
  Clock,
  LogOut,
} from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import {
  ETIQUETA_ESTADO,
  type Ticket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";
import { fetchUserRole, getRouteForRole } from "@/lib/auth";

type TicketPublicoCuadrilla = Omit<Ticket, "reporter_phone">;

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const COLUMNAS_CUADRILLA =
  "id, estado, riesgo, jurisdiccion, empresa_id, direccion, lat, lng, foto_antes_url, foto_despues_url, analisis, oficio_url, created_at, updated_at";

const BADGE_RIESGO: Record<NivelRiesgo, { texto: string; clase: string }> = {
  critico: { texto: "CRÍTICO", clase: "bg-riesgo-critico text-white" },
  medio: { texto: "MEDIO", clase: "bg-riesgo-medio text-slate-950" },
  bajo: { texto: "BAJO", clase: "bg-riesgo-bajo text-white" },
};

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
  const handleCerrarSesion = async () => {
    try {
      const supabase = getSupabaseClient();
      await supabase.auth.signOut();
    } finally {
      router.replace("/");
    }
  };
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
  const [accionOrdenLoading, setAccionOrdenLoading] = useState<"llamar" | "aceptar" | null>(null);
  const [mensajeAccionOrden, setMensajeAccionOrden] = useState<string | null>(null);
  const [errorAccionOrden, setErrorAccionOrden] = useState<string | null>(null);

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

      const { data, error } = await supabase
        .from("tickets")
        .select(COLUMNAS_CUADRILLA)
        .in("estado", ["aprobado", "despachado", "cerrado"])
        .order("updated_at", { ascending: false });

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


  const handleReintentarLlamada = async (orden: TicketPublicoCuadrilla) => {
    setAccionOrdenLoading("llamar");
    setErrorAccionOrden(null);
    setMensajeAccionOrden(null);
    try {
      const res = await fetch(`${API_URL}/api/tickets/${orden.id}/llamar`, {
        method: "POST",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(extraerMensajeError(body, res.status));
      }
      setMensajeAccionOrden(`Se solicitó un nuevo intento de llamada para la orden #${orden.id}.`);
    } catch (e) {
      setErrorAccionOrden(
        e instanceof Error ? e.message : "No se pudo reintentar la llamada."
      );
    } finally {
      setAccionOrdenLoading(null);
    }
  };

  const handleAceptarOrdenWeb = async (orden: TicketPublicoCuadrilla) => {
    setAccionOrdenLoading("aceptar");
    setErrorAccionOrden(null);
    setMensajeAccionOrden(null);
    try {
      const res = await fetch(`${API_URL}/api/tickets/${orden.id}/aceptar-orden`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          aceptado: true,
          empresa_id: orden.empresa_id ?? 1,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(extraerMensajeError(body, res.status));
      }
      const actualizada: Ticket = await res.json();
      const { reporter_phone: _omit, ...limpia } = actualizada;
      void _omit;
      setOrdenes((prev) =>
        prev.map((o) => (o.id === limpia.id ? limpia : o))
      );
      setMensajeAccionOrden(`Orden #${orden.id} aceptada desde la web. Ya puedes subir la foto del después.`);
    } catch (e) {
      setErrorAccionOrden(
        e instanceof Error ? e.message : "No se pudo aceptar la orden desde la web."
      );
    } finally {
      setAccionOrdenLoading(null);
    }
  };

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

      const res = await fetch(
        `${API_URL}/api/tickets/${ordenActiva.id}/foto-despues`,
        {
          method: "POST",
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
      setMensajeExito("Foto recibida. Pendiente de verificación.");
    } catch (err) {
      setErrorCierre(
        err instanceof Error ? err.message : "No se pudo subir la foto"
      );
    } finally {
      setEnviandoCierre(false);
    }
  };

  const googleMapsUrl = ordenActiva
    ? `https://www.google.com/maps/dir/?api=1&destination=${ordenActiva.lat},${ordenActiva.lng}`
    : "#";
  const wazeUrl = ordenActiva
    ? `https://waze.com/ul?ll=${ordenActiva.lat},${ordenActiva.lng}&navigate=yes`
    : "#";

  const badgeRiesgo = ordenActiva?.riesgo
    ? BADGE_RIESGO[ordenActiva.riesgo]
    : null;

  const fotoYaEnviadaEnDespachado =
    ordenActiva?.estado === "despachado" &&
    Boolean(ordenActiva.foto_despues_url);

  if (!autorizado && !errorCarga) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen flex items-center justify-center bg-surface-muted text-xs text-slate-500"
      >
        Verificando sesión de cuadrilla...
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-surface-muted text-ink">
      <header className="sticky top-0 z-30 bg-navy px-4 py-3.5 text-white shadow-xs">
        <div className="mx-auto flex max-w-md items-center justify-between">
          <div className="flex items-center gap-2">
            <Wrench className="h-4 w-4 text-brand" />
            <span className="text-sm font-bold tracking-tight">
              GuardaRed · Cuadrilla
            </span>
          </div>
          <div className="flex items-center gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-1 text-xs text-slate-300 hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Inicio
          </Link>
            <button
              type="button"
              onClick={handleCerrarSesion}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-200 transition hover:bg-slate-800 hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" />
              Cerrar sesión
            </button>
          </div>
        </div>
      </header>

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
          <div className="flex items-center justify-between">
            <h1 className="text-xs font-bold tracking-wider text-slate-500 uppercase">
              Órdenes asignadas ({ordenes.length})
            </h1>
            <span className="text-[11px] text-slate-400">En terreno</span>
          </div>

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
              <p className="text-xs text-slate-500">
                Cuando la municipalidad apruebe y se despache un ticket,
                aparecerá aquí.
              </p>
            </div>
          ) : (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {ordenes.map((o) => {
                const activa = ordenActiva?.id === o.id;
                return (
                  <button
                    key={o.id}
                    type="button"
                    aria-pressed={activa}
                    onClick={() => {
                      setOrdenActivaId(o.id);
                      setOrdenSolicitadaNoDisponible(false);
                      setErrorCierre(null);
                      setMensajeExito(null);
                    }}
                    className={`shrink-0 rounded-xl border px-3.5 py-2 text-left transition ${
                      activa
                        ? "border-brand bg-brand text-white shadow-xs"
                        : "border-slate-200 bg-white text-slate-800 hover:bg-slate-50"
                    }`}
                  >
                    <p className="text-xs font-bold">Orden #{o.id}</p>
                    <p
                      className={`text-[10px] ${
                        activa ? "text-blue-100" : "text-slate-500"
                      }`}
                    >
                      {ETIQUETA_ESTADO[o.estado]}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {ordenActiva && (
          <>
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[11px] font-bold tracking-wider text-brand uppercase">
                    ORDEN DE TRABAJO #{ordenActiva.id}
                  </span>
                  <h2 className="mt-0.5 text-lg font-bold text-slate-900">
                    {ordenActiva.direccion ??
                      `${ordenActiva.lat.toFixed(4)}, ${ordenActiva.lng.toFixed(4)}`}
                  </h2>
                </div>

                {badgeRiesgo && (
                  <span
                    className={`${badgeRiesgo.clase} shrink-0 rounded-full px-2.5 py-1 text-[10px] font-bold uppercase`}
                  >
                    {badgeRiesgo.texto}
                  </span>
                )}
              </div>

              <div className="flex items-center gap-1.5 text-xs text-slate-500">
                <MapPin className="h-4 w-4 shrink-0 text-slate-400" />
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
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-brand py-3 text-xs font-semibold text-white transition hover:bg-brand-hover"
                >
                  <Navigation className="h-4 w-4" />
                  Google Maps
                </a>
                <a
                  href={wazeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-navy py-3 text-xs font-semibold text-white transition hover:opacity-90"
                >
                  <ExternalLink className="h-4 w-4" />
                  Abrir Waze
                </a>
              </div>

              {ordenActiva.foto_antes_url && (
                <div className="space-y-1.5 pt-1">
                  <p className="text-[11px] font-semibold text-slate-500 uppercase">
                    Evidencia inicial del punto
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
                <div className="flex items-center gap-2 text-amber-950">
                  <Clock className="h-4 w-4 shrink-0 text-amber-700" />
                  <h3 className="text-sm font-bold">
                    Esperando confirmación del jefe de cuadrilla
                  </h3>
                </div>
                <p className="text-xs text-amber-900">
                  El despacho fue aprobado y está pendiente de confirmación por voz. Si la llamada no se concreta, puedes reintentarla o aceptar la orden aquí.
                </p>
                {errorAccionOrden && (
                  <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-riesgo-critico">
                    {errorAccionOrden}
                  </p>
                )}
                {mensajeAccionOrden && (
                  <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
                    {mensajeAccionOrden}
                  </p>
                )}
                <div className="flex flex-wrap gap-2.5 pt-1">
                  <button
                    type="button"
                    disabled={accionOrdenLoading !== null}
                    onClick={() => handleReintentarLlamada(ordenActiva)}
                    className="rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-xs font-semibold text-amber-950 transition hover:bg-amber-100 disabled:opacity-50"
                  >
                    {accionOrdenLoading === "llamar" ? "Llamando..." : "Reintentar llamada"}
                  </button>
                  <button
                    type="button"
                    disabled={accionOrdenLoading !== null}
                    onClick={() => handleAceptarOrdenWeb(ordenActiva)}
                    className="rounded-xl bg-brand px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-hover disabled:opacity-50"
                  >
                    {accionOrdenLoading === "aceptar" ? "Aceptando..." : "Aceptar orden desde web"}
                  </button>
                </div>
              </section>
            )}

            {ordenActiva.estado === "cerrado" && (
              <section className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5 space-y-3">
                <div className="flex items-center gap-2 text-emerald-800">
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                  <h3 className="text-sm font-bold">Orden cerrada</h3>
                </div>
                <p className="text-xs text-emerald-700">
                  El ticket figura cerrado con registro fotográfico posterior.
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
                    Evidencia posterior en terreno
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {fotoYaEnviadaEnDespachado
                      ? "Foto enviada, en verificación. Puedes reemplazarla si necesitas subir otra toma."
                      : "Sube una fotografía del trabajo realizado en el tendido."}
                  </p>
                </div>

                {fotoYaEnviadaEnDespachado && ordenActiva.foto_despues_url && (
                  <div className="space-y-1.5">
                    <span className="inline-block rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-bold text-amber-900">
                      Foto enviada, en verificación
                    </span>
                    <div className="h-44 overflow-hidden rounded-xl border border-amber-200 bg-slate-100">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={ordenActiva.foto_despues_url}
                        alt={`Foto del después enviada para la orden #${ordenActiva.id}`}
                        className="h-full w-full object-cover"
                      />
                    </div>
                  </div>
                )}

                <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center transition hover:border-brand hover:bg-blue-50/40">
                  <Camera className="h-6 w-6 text-brand" />
                  <span className="mt-2 text-xs font-semibold text-slate-800">
                    {archivoFoto
                      ? archivoFoto.name
                      : "Tomar foto o seleccionar imagen"}
                  </span>
                  <span className="mt-0.5 text-[11px] text-slate-400">
                    JPEG, PNG o WebP · Máximo 10 MB
                  </span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    capture="environment"
                    onChange={handleSeleccionarFoto}
                    className="sr-only"
                  />
                </label>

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

                <button
                  type="submit"
                  disabled={enviandoCierre || !archivoFoto}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-whatsapp py-3.5 text-sm font-semibold text-white transition hover:bg-whatsapp-hover disabled:opacity-50"
                >
                  <Upload className="h-4 w-4" />
                  {enviandoCierre ? "Subiendo foto..." : "Subir foto del después"}
                </button>
              </form>
            )}
          </>
        )}
      </main>
    </div>
  );
}
