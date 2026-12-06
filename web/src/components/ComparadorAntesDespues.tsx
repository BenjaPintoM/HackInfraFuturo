"use client";

import React, { useCallback, useRef, useState } from "react";
import {
  CheckCircle2,
  Columns2,
  MoveHorizontal,
  SlidersHorizontal,
} from "lucide-react";
import type { EstadoVerificacion } from "@/lib/verificacion";

interface ComparadorAntesDespuesProps {
  ticketId: number;
  fotoAntesUrl: string;
  fotoDespuesUrl: string;
  estadoVerificacion?: EstadoVerificacion | null;
  confianzaVerificacion?: number | null;
  /** Altura Tailwind del contenedor principal. */
  alturaClase?: string;
  /** Muestra la confianza de la verificación (panel municipal, no al vecino). */
  mostrarConfianza?: boolean;
}

export function ComparadorAntesDespues({
  ticketId,
  fotoAntesUrl,
  fotoDespuesUrl,
  estadoVerificacion,
  confianzaVerificacion,
  alturaClase = "h-56 sm:h-64",
  mostrarConfianza = false,
}: ComparadorAntesDespuesProps) {
  const [posicion, setPosicion] = useState(50);
  const [modo, setModo] = useState<"deslizador" | "lado">("deslizador");
  const [arrastrando, setArrastrando] = useState(false);
  const [errorAntes, setErrorAntes] = useState(false);
  const [errorDespues, setErrorDespues] = useState(false);
  const contenedorRef = useRef<HTMLDivElement | null>(null);

  const actualizarDesdeClienteX = useCallback((clientX: number) => {
    const el = contenedorRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0) return;
    const porcentaje = ((clientX - rect.left) / rect.width) * 100;
    setPosicion(Math.max(4, Math.min(96, Math.round(porcentaje))));
  }, []);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    setArrastrando(true);
    actualizarDesdeClienteX(e.clientX);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!arrastrando) return;
    actualizarDesdeClienteX(e.clientX);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    setArrastrando(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      setPosicion((p) => Math.max(4, p - 5));
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      setPosicion((p) => Math.min(96, p + 5));
    } else if (e.key === "Home") {
      e.preventDefault();
      setPosicion(4);
    } else if (e.key === "End") {
      e.preventDefault();
      setPosicion(96);
    }
  };

  const etiquetaDespues =
    estadoVerificacion === "verificada"
      ? mostrarConfianza && confianzaVerificacion != null
        ? `Después · verificado ${Math.round(confianzaVerificacion * 100)}%`
        : "Después · verificado"
      : estadoVerificacion === "rechazada"
        ? "Después · Revisar"
        : "Después · En revisión";

  const claseBadgeDespues =
    estadoVerificacion === "verificada"
      ? "bg-emerald-700/95 text-white ring-1 ring-emerald-300/40"
      : estadoVerificacion === "rechazada"
        ? "bg-amber-600/95 text-white"
        : "bg-slate-900/85 text-white";

  return (
    <div className="space-y-2">
      {modo === "deslizador" && !errorAntes && !errorDespues ? (
        <div
          ref={contenedorRef}
          role="slider"
          tabIndex={0}
          aria-label={`Comparador antes y después de la poda para el ticket #${ticketId}`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={posicion}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          onKeyDown={handleKeyDown}
          className={`relative ${alturaClase} w-full cursor-ew-resize select-none touch-none overflow-hidden rounded-xl border border-slate-200 bg-slate-100 shadow-2xs`}
        >
          {/* Capa base: foto DESPUÉS */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={fotoDespuesUrl}
            alt={`Ticket #${ticketId} después de la poda`}
            draggable={false}
            onError={() => setErrorDespues(true)}
            className="pointer-events-none h-full w-full object-cover"
          />

          {/* Capa superior recortada: foto ANTES */}
          <div
            aria-hidden="true"
            style={{ clipPath: `inset(0 ${100 - posicion}% 0 0)` }}
            className="pointer-events-none absolute inset-0"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={fotoAntesUrl}
              alt=""
              draggable={false}
              onError={() => setErrorAntes(true)}
              className="h-full w-full object-cover"
            />
          </div>

          {/* Etiquetas de esquina */}
          <span className="pointer-events-none absolute top-2.5 left-2.5 rounded-full bg-navy/85 px-2.5 py-1 text-2xs font-bold tracking-wide text-white shadow-sm backdrop-blur-xs">
            Antes
          </span>
          <span
            className={`pointer-events-none absolute top-2.5 right-2.5 inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-2xs font-bold tracking-wide shadow-sm backdrop-blur-xs ${claseBadgeDespues}`}
          >
            {estadoVerificacion === "verificada" && (
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            )}
            {etiquetaDespues}
          </span>

          {/* Línea divisoria y tirador central */}
          <div
            aria-hidden="true"
            style={{ left: `${posicion}%` }}
            className="pointer-events-none absolute inset-y-0 -translate-x-1/2"
          >
            <div className="h-full w-0.5 bg-white shadow-[0_0_8px_rgba(15,23,42,0.75)]" />
            <div
              className={`absolute top-1/2 left-1/2 flex h-9 w-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-2 border-white bg-navy text-white shadow-md transition-transform ${
                arrastrando ? "scale-110 bg-brand" : ""
              }`}
            >
              <MoveHorizontal className="h-4 w-4" />
            </div>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <figure>
            <div className="flex h-40 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
              {!errorAntes ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={fotoAntesUrl}
                  alt={`Foto del reporte #${ticketId}, antes de la poda`}
                  onError={() => setErrorAntes(true)}
                  className="h-full w-full object-cover"
                />
              ) : (
                <p className="px-3 text-center text-xs text-slate-600">
                  Foto anterior no disponible.
                </p>
              )}
            </div>
            <figcaption className="mt-1 text-xs font-medium text-slate-600">
              Antes de la poda
            </figcaption>
          </figure>
          <figure>
            <div className="flex h-40 items-center justify-center overflow-hidden rounded-xl border border-emerald-200 bg-slate-100">
              {!errorDespues ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={fotoDespuesUrl}
                  alt={`Foto del ticket #${ticketId}, después de la poda`}
                  onError={() => setErrorDespues(true)}
                  className="h-full w-full object-cover"
                />
              ) : (
                <p className="px-3 text-center text-xs text-slate-600">
                  Foto posterior no disponible.
                </p>
              )}
            </div>
            <figcaption className="mt-1 text-xs font-medium text-emerald-800">
              {etiquetaDespues}
            </figcaption>
          </figure>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 text-2xs text-slate-600">
        <span>
          {modo === "deslizador"
            ? "Arrastra el divisor para comparar el despeje antes y después."
            : "Vista comparativa lado a lado."}
        </span>
        {!errorAntes && !errorDespues && (
          <div
            role="group"
            aria-label="Modo de visualización de fotos"
            className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5"
          >
            <button
              type="button"
              aria-pressed={modo === "deslizador"}
              onClick={() => setModo("deslizador")}
              className={`inline-flex items-center gap-1 rounded-md px-2 py-1 font-semibold transition ${
                modo === "deslizador"
                  ? "bg-white text-slate-900 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <SlidersHorizontal className="h-3 w-3" aria-hidden="true" />
              Cortina
            </button>
            <button
              type="button"
              aria-pressed={modo === "lado"}
              onClick={() => setModo("lado")}
              className={`inline-flex items-center gap-1 rounded-md px-2 py-1 font-semibold transition ${
                modo === "lado"
                  ? "bg-white text-slate-900 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Columns2 className="h-3 w-3" aria-hidden="true" />
              Lado a lado
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
