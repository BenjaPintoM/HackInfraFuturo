"use client";

import React, { useEffect, useMemo, useState } from "react";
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
} from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import {
  ETIQUETA_ESTADO,
  COLOR_RIESGO,
  type Ticket,
} from "@/contracts/typescript/contrato";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const STORAGE_BUCKET =
  process.env.NEXT_PUBLIC_SUPABASE_BUCKET ?? "evidencias";

const COLUMNAS_CUADRILLA =
  "id, estado, riesgo, jurisdiccion, direccion, lat, lng, foto_antes_url, foto_despues_url, analisis, orden_url, created_at, updated_at";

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
  return `Error ${status} al cerrar la orden`;
}

export default function VistaCuadrillaPage() {
  const [ordenes, setOrdenes] = useState<Ticket[]>([]);
  const [ordenActivaId, setOrdenActivaId] = useState<number | null>(null);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);

  const [archivoFoto, setArchivoFoto] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [enviandoCierre, setEnviandoCierre] = useState(false);
  const [errorCierre, setErrorCierre] = useState<string | null>(null);
  const [mensajeExito, setMensajeExito] = useState<string | null>(null);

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

      channel = supabase
        .channel("cuadrilla-ordenes-realtime")
        .on(
          "postgres_changes",
          { event: "*", schema: "public", table: "tickets" },
          (payload) => {
            if (!montado) return;
            if (payload.eventType === "INSERT") {
              const nuevo = payload.new as Ticket;
              if (["aprobado", "despachado", "cerrado"].includes(nuevo.estado)) {
                setOrdenes((prev) =>
                  prev.some((t) => t.id === nuevo.id) ? prev : [nuevo, ...prev]
                );
                setOrdenActivaId((prevId) => prevId ?? nuevo.id);
              }
            } else if (payload.eventType === "UPDATE") {
              const actualizado = payload.new as Ticket;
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

      const lista = (data ?? []) as unknown as Ticket[];
      setOrdenes(lista);
      const primeraPendiente = lista.find((t) => t.estado !== "cerrado");
      setOrdenActivaId(primeraPendiente?.id ?? lista[0]?.id ?? null);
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
  }, []);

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

  const handleCerrarOrden = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ordenActiva) return;
    if (!archivoFoto) {
      setErrorCierre("Debes tomar o adjuntar una fotografía del trabajo realizado.");
      return;
    }

    setEnviandoCierre(true);
    setErrorCierre(null);
    setMensajeExito(null);

    try {
      const supabase = getSupabaseClient();
      const extension = archivoFoto.name.split(".").pop() || "jpg";
      const rutaArchivo = `tickets/${ordenActiva.id}/despues-${Date.now()}.${extension}`;

      const { error: uploadError } = await supabase.storage
        .from(STORAGE_BUCKET)
        .upload(rutaArchivo, archivoFoto, {
          cacheControl: "3600",
          upsert: true,
        });

      if (uploadError) {
        throw new Error(
          `No se pudo subir la imagen (${uploadError.message}). Verifica el bucket "${STORAGE_BUCKET}".`
        );
      }

      const { data: publicData } = supabase.storage
        .from(STORAGE_BUCKET)
        .getPublicUrl(rutaArchivo);

      const res = await fetch(`${API_URL}/api/tickets/${ordenActiva.id}/cerrar`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ foto_despues_url: publicData.publicUrl }),
      });

      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(extraerMensajeError(body, res.status));
      }

      const ticketCerrado = (await res.json()) as Ticket;
      setOrdenes((prev) =>
        prev.map((o) => (o.id === ticketCerrado.id ? ticketCerrado : o))
      );
      setArchivoFoto(null);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
      setMensajeExito(
        `Orden #${ticketCerrado.id} verificada y cerrada correctamente.`
      );
    } catch (err) {
      setErrorCierre(
        err instanceof Error ? err.message : "No se pudo completar el cierre"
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

  return (
    <div className="min-h-screen flex flex-col bg-surface-muted text-ink">
      {/* Cabecera móvil compacta */}
      <header className="sticky top-0 z-30 bg-navy px-4 py-3.5 text-white shadow-xs">
        <div className="mx-auto flex max-w-md items-center justify-between">
          <div className="flex items-center gap-2">
            <Wrench className="h-4 w-4 text-brand" />
            <span className="text-sm font-bold tracking-tight">
              GuardaRed · Cuadrilla
            </span>
          </div>
          <Link
            href="/"
            className="inline-flex items-center gap-1 text-xs text-slate-300 hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Inicio
          </Link>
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

        {/* Selector horizontal de órdenes asignadas */}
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
                Cuando la municipalidad apruebe un ticket, aparecerá aquí
                automáticamente.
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
                    onClick={() => {
                      setOrdenActivaId(o.id);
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

        {/* Detalle de la orden activa */}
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

                {ordenActiva.riesgo && (
                  <span
                    style={{ backgroundColor: COLOR_RIESGO[ordenActiva.riesgo] }}
                    className="shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold text-white uppercase"
                  >
                    {ordenActiva.riesgo}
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

              {/* Botones GPS: Google Maps y Waze */}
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
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-navy py-3 text-xs font-semibold text-white transition hover:bg-slate-800"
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

            {/* Formulario de cierre en terreno */}
            {ordenActiva.estado === "cerrado" ? (
              <section className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5 space-y-3">
                <div className="flex items-center gap-2 text-emerald-800">
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                  <h3 className="text-sm font-bold">
                    Orden cerrada y verificada
                  </h3>
                </div>
                <p className="text-xs text-emerald-700">
                  La evidencia posterior ya fue validada y el vecino recibió
                  notificación del cierre.
                </p>
                {ordenActiva.foto_despues_url && (
                  <div className="h-44 overflow-hidden rounded-xl border border-emerald-200 bg-white">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={ordenActiva.foto_despues_url}
                      alt={`Fotografía posterior de cierre de la orden #${ordenActiva.id}`}
                      className="h-full w-full object-cover"
                    />
                  </div>
                )}
              </section>
            ) : (
              <form
                onSubmit={handleCerrarOrden}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4"
              >
                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Cierre de trabajo en terreno
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Sube una foto del tendido despejado para que la IA verifique
                    la poda y cierre el ticket.
                  </p>
                </div>

                <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center transition hover:border-brand hover:bg-blue-50/40">
                  <Camera className="h-6 w-6 text-brand" />
                  <span className="mt-2 text-xs font-semibold text-slate-800">
                    {archivoFoto
                      ? archivoFoto.name
                      : "Tomar foto o seleccionar imagen"}
                  </span>
                  <span className="mt-0.5 text-[11px] text-slate-400">
                    JPG, PNG o WebP · Cámara trasera recomendada
                  </span>
                  <input
                    type="file"
                    accept="image/*"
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
                      alt="Vista previa de fotografía posterior a la poda"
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
                  {enviandoCierre
                    ? "Subiendo y verificando con IA..."
                    : "Subir foto y cerrar orden"}
                </button>
              </form>
            )}
          </>
        )}
      </main>
    </div>
  );
}
