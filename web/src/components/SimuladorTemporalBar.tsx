"use client";

import React from "react";
import {
  CloudLightning,
  CloudRain,
  Wind,
  ShieldCheck,
  AlertTriangle,
  RotateCcw,
  Users,
} from "lucide-react";
import {
  ESCENARIO_REAL,
  HOGARES_REF_POR_PUNTO,
  PRESETS_TEMPORAL,
  formatearDecimalCl,
  type EscenarioTemporal,
  type PresetTemporal,
  type ResumenSimulacion,
} from "@/lib/simulador";

interface SimuladorTemporalBarProps {
  escenario: EscenarioTemporal;
  resumen: ResumenSimulacion;
  onChange: (escenario: EscenarioTemporal) => void;
  onFocoNuevoCritico?: () => void;
  onFocoProtegido?: () => void;
}

export function SimuladorTemporalBar({
  escenario,
  resumen,
  onChange,
  onFocoNuevoCritico,
  onFocoProtegido,
}: SimuladorTemporalBarProps) {
  const seleccionarPreset = (preset: PresetTemporal) => {
    onChange({
      activo: preset.activo,
      preset: preset.id,
      rafagaKmh: preset.rafagaKmh,
      lluviaMm: preset.lluviaMm,
    });
  };

  return (
    <div
      className={`rounded-xl border transition-colors ${
        escenario.activo
          ? "border-red-200 bg-gradient-to-br from-slate-900 via-navy to-slate-900 text-white shadow-sm"
          : "border-slate-200 bg-slate-50/90 text-slate-900"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5">
        <div className="flex items-center gap-2">
          <span
            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${
              escenario.activo
                ? "bg-red-500/20 text-red-300 ring-1 ring-red-400/40"
                : "bg-blue-100 text-brand"
            }`}
          >
            <CloudLightning className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <p className="text-xs font-bold leading-tight">
              Simulador de temporal
            </p>
            <p
              className={`text-2xs leading-tight ${
                escenario.activo ? "text-slate-300" : "text-slate-600"
              }`}
            >
              {escenario.activo
                ? `Escenario activo · factor ×${formatearDecimalCl(resumen.multiplicador)} sobre puntaje visual`
                : "Prueba cómo escala el mapa ante un frente de viento y lluvia"}
            </p>
          </div>
        </div>

        <div
          role="group"
          aria-label="Escenarios climáticos de simulación"
          className="flex flex-wrap items-center gap-1.5"
        >
          {PRESETS_TEMPORAL.map((preset) => {
            const seleccionado = escenario.preset === preset.id;
            const esCritico = preset.id === "ago2024";
            return (
              <button
                key={preset.id}
                type="button"
                aria-pressed={seleccionado}
                onClick={() => seleccionarPreset(preset)}
                className={`inline-flex min-h-8 items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  seleccionado
                    ? esCritico
                      ? "bg-riesgo-critico text-white shadow-2xs"
                      : preset.activo
                        ? "bg-amber-500 text-slate-950 shadow-2xs"
                        : "bg-navy text-white shadow-2xs"
                    : escenario.activo
                      ? "border border-slate-700 bg-slate-800/80 text-slate-200 hover:bg-slate-700"
                      : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                }`}
              >
                {preset.etiqueta}
              </button>
            );
          })}
        </div>
      </div>

      {escenario.activo && (
        <div className="space-y-3 border-t border-slate-700/80 px-3.5 py-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-slate-200">
                  <Wind className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                  Ráfagas máximas
                </span>
                <span className="font-mono font-bold text-white">
                  {escenario.rafagaKmh} km/h{" "}
                  <span className="text-2xs font-medium text-amber-300">
                    (×{resumen.factorViento.toFixed(1).replace(".", ",")})
                  </span>
                </span>
              </span>
              <input
                type="range"
                min={10}
                max={110}
                step={5}
                value={escenario.rafagaKmh}
                onChange={(e) =>
                  onChange({
                    activo: true,
                    preset: "personalizado",
                    rafagaKmh: Number(e.target.value),
                    lluviaMm: escenario.lluviaMm,
                  })
                }
                aria-label="Ráfagas máximas simuladas en kilómetros por hora"
                className="h-2 w-full cursor-pointer accent-red-500"
              />
            </label>

            <label className="block space-y-1">
              <span className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-slate-200">
                  <CloudRain className="h-3.5 w-3.5 text-sky-300" aria-hidden="true" />
                  Lluvia acumulada 72 h
                </span>
                <span className="font-mono font-bold text-white">
                  {escenario.lluviaMm} mm{" "}
                  <span className="text-2xs font-medium text-sky-300">
                    (×{resumen.factorLluvia.toFixed(1).replace(".", ",")})
                  </span>
                </span>
              </span>
              <input
                type="range"
                min={0}
                max={60}
                step={5}
                value={escenario.lluviaMm}
                onChange={(e) =>
                  onChange({
                    activo: true,
                    preset: "personalizado",
                    rafagaKmh: escenario.rafagaKmh,
                    lluviaMm: Number(e.target.value),
                  })
                }
                aria-label="Precipitación acumulada simulada en milímetros"
                className="h-2 w-full cursor-pointer accent-sky-400"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <button
              type="button"
              disabled={resumen.criticosSimulados === 0 || !onFocoNuevoCritico}
              onClick={onFocoNuevoCritico}
              className="flex items-start gap-2.5 rounded-xl border border-red-500/40 bg-red-950/50 px-3 py-2 text-left transition hover:bg-red-950/80 disabled:cursor-default disabled:hover:bg-red-950/50"
            >
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-red-400"
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className="text-sm font-bold leading-tight text-white">
                  {resumen.criticosSimulados}{" "}
                  <span className="text-xs font-semibold text-red-200">
                    {resumen.criticosSimulados === 1 ? "crítico activo" : "críticos activos"}
                  </span>
                </p>
                <p className="mt-0.5 text-2xs text-red-200">
                  {resumen.nuevosCriticos > 0
                    ? `+${resumen.nuevosCriticos} ${
                        resumen.nuevosCriticos === 1 ? "nuevo escalado" : "nuevos escalados"
                      } por el frente`
                    : `Igual que pronóstico actual (${resumen.criticosActuales})`}
                </p>
              </div>
            </button>

            <button
              type="button"
              disabled={
                (resumen.protegidosEnTemporal === 0 &&
                  resumen.totalCerrados === 0) ||
                !onFocoProtegido
              }
              onClick={onFocoProtegido}
              className="flex items-start gap-2.5 rounded-xl border border-emerald-500/40 bg-emerald-950/50 px-3 py-2 text-left transition hover:bg-emerald-950/80 disabled:cursor-default disabled:hover:bg-emerald-950/50"
            >
              <ShieldCheck
                className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400"
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className="text-sm font-bold leading-tight text-white">
                  {resumen.protegidosEnTemporal}{" "}
                  <span className="text-xs font-semibold text-emerald-200">
                    {resumen.protegidosEnTemporal === 1
                      ? "punto ya salvado"
                      : "puntos ya salvados"}
                  </span>
                </p>
                <p className="mt-0.5 text-2xs text-emerald-200">
                  {resumen.protegidosEnTemporal > 0
                    ? "Podados a tiempo · ver antes/después →"
                    : resumen.totalCerrados > 0
                      ? `${resumen.totalCerrados} cerrados · ver antes/después →`
                      : "Aún sin podas cerradas"}
                </p>
              </div>
            </button>

            <div
              title={`Estimación referencial: ~${HOGARES_REF_POR_PUNTO} clientes urbanos por punto crítico neutralizado`}
              className="flex items-start gap-2.5 rounded-xl border border-slate-700 bg-slate-800/70 px-3 py-2"
            >
              <Users
                className="mt-0.5 h-4 w-4 shrink-0 text-lima"
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className="text-sm font-bold leading-tight text-white">
                  {resumen.hogaresProtegidosEst > 0
                    ? `~${resumen.hogaresProtegidosEst.toLocaleString("es-CL")}`
                    : "—"}{" "}
                  <span className="text-xs font-semibold text-slate-200">
                    hogares (est.)
                  </span>
                </p>
                <p className="mt-0.5 text-2xs text-slate-300">
                  Ref. ~{HOGARES_REF_POR_PUNTO} clientes/tramo despejado
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-2xs text-slate-300">
            <span>
              Simulación visual en vivo: no modifica los reportes reales ni envía alertas.
            </span>
            <button
              type="button"
              onClick={() => onChange(ESCENARIO_REAL)}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 font-semibold text-slate-200 transition hover:bg-slate-800 hover:text-white"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              Volver a real
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
