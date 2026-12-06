"use client";

import React from "react";
import { ShieldCheck, Sparkles } from "lucide-react";
import type { Ticket } from "@/contracts/typescript/contrato";
import {
  UMBRAL_CRITICO,
  UMBRAL_MEDIO,
  formatearDecimalCl,
  type EscenarioTemporal,
  type EvaluacionTemporal,
} from "@/lib/simulador";

interface MedidorRiesgoIAProps {
  ticket: Ticket;
  evaluacion: EvaluacionTemporal | null;
  escenario: EscenarioTemporal;
}

const ESCALA_MAX = 2.0;

export function MedidorRiesgoIA({
  ticket,
  evaluacion,
  escenario,
}: MedidorRiesgoIAProps) {
  const puntajeVisual = evaluacion?.puntajeVisual ?? null;
  if (puntajeVisual === null || ticket.estado === "descartado") {
    return null;
  }

  const simulado = escenario.activo;
  const factorV = simulado
    ? evaluacion?.factorViento ?? 1.0
    : ticket.riesgo_detalle?.factor_viento ?? 1.0;
  const factorLl = simulado
    ? evaluacion?.factorLluvia ?? 1.0
    : ticket.riesgo_detalle?.factor_lluvia ?? 1.0;

  const indice =
    (simulado
      ? evaluacion?.indiceSimulado
      : ticket.riesgo_detalle?.indice) ??
    Math.round(puntajeVisual * factorV * factorLl * 100) / 100;

  const nivel =
    (simulado ? evaluacion?.nivelSimulado : ticket.riesgo) ?? "bajo";

  const porcentajeBarra = Math.max(
    4,
    Math.min(100, Math.round((indice / ESCALA_MAX) * 100))
  );
  const posUmbralMedio = Math.round((UMBRAL_MEDIO / ESCALA_MAX) * 100);
  const posUmbralCritico = Math.round((UMBRAL_CRITICO / ESCALA_MAX) * 100);

  const protegido = Boolean(simulado && evaluacion?.protegidoPorPoda);
  const esCritico = nivel === "critico";

  const colorBarra = protegido
    ? "bg-emerald-600"
    : esCritico
      ? "bg-riesgo-critico"
      : nivel === "medio"
        ? "bg-riesgo-medio"
        : "bg-riesgo-bajo";

  const rafagaMostrada = simulado
    ? escenario.rafagaKmh
    : ticket.clima?.rafaga_max_kmh != null
      ? Math.round(ticket.clima.rafaga_max_kmh)
      : null;

  const lluviaMostrada = simulado
    ? escenario.lluviaMm
    : ticket.clima?.precipitacion_total_mm != null
      ? Math.round(ticket.clima.precipitacion_total_mm)
      : null;

  return (
    <div
      className={`space-y-2.5 rounded-xl border p-3 ${
        protegido
          ? "border-emerald-200 bg-emerald-50/70"
          : simulado && esCritico
            ? "border-red-200 bg-red-50/70"
            : "border-slate-200 bg-slate-50/90"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-900">
          {protegido ? (
            <ShieldCheck
              className="h-3.5 w-3.5 text-emerald-700"
              aria-hidden="true"
            />
          ) : (
            <Sparkles className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
          )}
          IA explicable · fórmula determinista
        </span>

        <span
          className={`rounded-full px-2 py-0.5 font-mono text-2xs font-bold ${
            protegido
              ? "bg-emerald-700 text-white"
              : esCritico
                ? "bg-riesgo-critico text-white"
                : nivel === "medio"
                  ? "bg-amber-200 text-slate-950"
                  : "bg-emerald-100 text-emerald-900"
          }`}
        >
          {protegido
            ? `Neutralizado (habría sido ${formatearDecimalCl(indice)})`
            : `Índice ${formatearDecimalCl(indice)}`}
        </span>
      </div>

      {/* Ecuación desglosada: Visual × Viento × Lluvia = Índice */}
      <div className="flex flex-wrap items-center gap-1 text-2xs">
        <span className="rounded-md border border-slate-200 bg-white px-2 py-1 font-semibold text-slate-800">
          Visual{" "}
          <strong className="font-mono text-slate-950">
            {formatearDecimalCl(puntajeVisual)}
          </strong>
        </span>
        <span aria-hidden="true" className="font-bold text-slate-400">
          ×
        </span>
        <span
          className={`rounded-md border px-2 py-1 font-semibold ${
            factorV > 1
              ? "border-amber-300 bg-amber-50 text-amber-950"
              : "border-slate-200 bg-white text-slate-800"
          }`}
        >
          Viento{" "}
          <strong className="font-mono">
            ×{factorV.toFixed(1).replace(".", ",")}
          </strong>
          {rafagaMostrada !== null && (
            <span className="ml-1 text-slate-500">({rafagaMostrada} km/h)</span>
          )}
        </span>
        <span aria-hidden="true" className="font-bold text-slate-400">
          ×
        </span>
        <span
          className={`rounded-md border px-2 py-1 font-semibold ${
            factorLl > 1
              ? "border-sky-300 bg-sky-50 text-sky-950"
              : "border-slate-200 bg-white text-slate-800"
          }`}
        >
          Lluvia{" "}
          <strong className="font-mono">
            ×{factorLl.toFixed(1).replace(".", ",")}
          </strong>
          {lluviaMostrada !== null && (
            <span className="ml-1 text-slate-500">({lluviaMostrada} mm)</span>
          )}
        </span>
        <span aria-hidden="true" className="font-bold text-slate-400">
          =
        </span>
        <span
          className={`font-mono text-xs font-extrabold ${
            protegido
              ? "text-emerald-800"
              : esCritico
                ? "text-riesgo-critico"
                : "text-slate-900"
          }`}
        >
          {formatearDecimalCl(indice)}
        </span>
      </div>

      {/* Barra con marcadores de umbral 0,50 (medio) y 1,00 (crítico) */}
      <div className="space-y-1">
        <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
          <div
            style={{ width: `${porcentajeBarra}%` }}
            className={`h-full rounded-full transition-all duration-300 ${colorBarra}`}
          />
          <span
            aria-hidden="true"
            style={{ left: `${posUmbralMedio}%` }}
            className="absolute inset-y-0 w-0.5 bg-slate-500/70"
          />
          <span
            aria-hidden="true"
            style={{ left: `${posUmbralCritico}%` }}
            className="absolute inset-y-0 w-0.5 bg-red-700"
          />
        </div>
        <div className="relative flex items-center justify-between text-[10px] font-semibold text-slate-600">
          <span>0,00</span>
          <span style={{ position: "absolute", left: `${posUmbralMedio}%`, transform: "translateX(-50%)" }}>
            0,50 Medio
          </span>
          <span
            style={{ position: "absolute", left: `${posUmbralCritico}%`, transform: "translateX(-50%)" }}
            className="font-bold text-riesgo-critico"
          >
            1,00 Crítico
          </span>
          <span>2,00+</span>
        </div>
      </div>
    </div>
  );
}
