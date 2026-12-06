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
  Play,
  Pause,
  Route,
  Navigation,
} from "lucide-react";
import {
  ESCENARIO_REAL,
  HOGARES_REF_POR_PUNTO,
  PASOS_FRENTE_72H,
  PRESETS_TEMPORAL,
  formatearDecimalCl,
  type EscenarioTemporal,
  type PresetTemporal,
  type ResumenSimulacion,
} from "@/lib/simulador";
import type { RutaPreventiva } from "@/lib/ruta";
import type { Ticket } from "@/contracts/typescript/contrato";

interface SimuladorTemporalBarProps {
  escenario: EscenarioTemporal;
  resumen: ResumenSimulacion;
  onChange: (escenario: EscenarioTemporal) => void;
  reproduciendo: boolean;
  pasoFrenteIdx: number | null;
  onTogglePlay72h: () => void;
  rutaActiva: boolean;
  ruta: RutaPreventiva;
  onToggleRuta: () => void;
  onSelectTicketRuta?: (ticket: Ticket) => void;
  onFocoNuevoCritico?: () => void;
  onFocoProtegido?: () => void;
}

export function SimuladorTemporalBar({
  escenario,
  resumen,
  onChange,
  reproduciendo,
  pasoFrenteIdx,
  onTogglePlay72h,
  rutaActiva,
  ruta,
  onToggleRuta,
  onSelectTicketRuta,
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

  const pasoActual =
    pasoFrenteIdx !== null ? PASOS_FRENTE_72H[pasoFrenteIdx] ?? null : null;
  const progresoPct =
    pasoFrenteIdx !== null
      ? Math.round((pasoFrenteIdx / (PASOS_FRENTE_72H.length - 1)) * 100)
      : 0;
  const tieneParadasRuta = ruta.paradas.length > 0;

  return (
    <div
      className={`rounded-xl border transition-colors ${
        escenario.activo
          ? "border-red-500/40 bg-gradient-to-br from-slate-900 via-navy to-slate-900 text-white shadow-sm"
          : "border-slate-200 bg-slate-50/90 text-slate-900"
      }`}
    >
      {/* Fila superior: controles de 1 clic para el escenario */}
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
              {escenario.activo ? "Radar de temporal activo" : "Simulador de temporal"}
            </p>
            <p
              className={`text-2xs leading-tight ${
                escenario.activo ? "text-slate-300" : "text-slate-600"
              }`}
            >
              {escenario.activo
                ? `${pasoActual ? `${pasoActual.etiqueta} · ` : ""}factor ×${formatearDecimalCl(resumen.multiplicador)} sobre puntaje visual`
                : "Anima el frente a 72 h o traza la ruta óptima de poda"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {/* Botón estrella para la demo: Play 72h */}
          <button
            type="button"
            onClick={onTogglePlay72h}
            className={`inline-flex min-h-8 items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-bold transition ${
              reproduciendo
                ? "bg-amber-400 text-slate-950 shadow-2xs hover:bg-amber-300"
                : "bg-riesgo-critico text-white shadow-2xs hover:bg-red-700"
            }`}
          >
            {reproduciendo ? (
              <>
                <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                Pausar 72 h
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                {pasoFrenteIdx === PASOS_FRENTE_72H.length - 1
                  ? "Repetir frente 72 h"
                  : "Simular frente 72 h"}
              </>
            )}
          </button>

          {/* Toggle de Ruta Preventiva Óptima */}
          <button
            type="button"
            disabled={!tieneParadasRuta}
            aria-pressed={rutaActiva}
            onClick={onToggleRuta}
            className={`inline-flex min-h-8 items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-semibold transition disabled:opacity-50 ${
              rutaActiva
                ? "bg-sky-500 text-slate-950 shadow-2xs hover:bg-sky-400"
                : escenario.activo
                  ? "border border-slate-700 bg-slate-800/80 text-slate-100 hover:bg-slate-700"
                  : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-100"
            }`}
          >
            <Route className="h-3.5 w-3.5" aria-hidden="true" />
            {rutaActiva ? "Ocultar ruta" : `Ruta óptima (${ruta.paradas.length})`}
          </button>

          {/* Presets rápidos */}
          <div
            role="group"
            aria-label="Escenarios climáticos de simulación"
            className="hidden flex-wrap items-center gap-1 sm:flex"
          >
            {PRESETS_TEMPORAL.map((preset) => {
              const seleccionado =
                escenario.preset === preset.id && !reproduciendo;
              return (
                <button
                  key={preset.id}
                  type="button"
                  aria-pressed={seleccionado}
                  onClick={() => seleccionarPreset(preset)}
                  className={`inline-flex min-h-8 items-center rounded-lg px-2 py-1 text-2xs font-semibold transition ${
                    seleccionado
                      ? preset.activo
                        ? "bg-white text-navy shadow-2xs"
                        : "bg-navy text-white shadow-2xs"
                      : escenario.activo
                        ? "border border-slate-700 bg-slate-800/70 text-slate-300 hover:bg-slate-700 hover:text-white"
                        : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {preset.etiqueta}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Cuerpo expandido del Simulador de Temporal */}
      {escenario.activo && (
        <div className="space-y-3 border-t border-slate-700/80 px-3.5 py-3">
          {/* Línea de tiempo animada 72h */}
          {pasoActual && (
            <div className="space-y-1.5 rounded-lg border border-slate-700/80 bg-slate-900/70 px-3 py-2">
              <div className="flex items-center justify-between text-2xs">
                <span className="font-bold text-amber-300">
                  {pasoActual.etiqueta}
                </span>
                <span className="font-mono text-slate-300">
                  {pasoActual.rafagaKmh} km/h · {pasoActual.lluviaMm} mm
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  style={{ width: `${progresoPct}%` }}
                  className="h-full rounded-full bg-gradient-to-r from-emerald-400 via-amber-400 to-red-500 transition-all duration-300"
                />
              </div>
              <div className="flex justify-between text-[10px] font-medium text-slate-400">
                <span>H+0</span>
                <span>H+24</span>
                <span>H+48</span>
                <span className="text-red-300">H+72 (Pico)</span>
              </div>
            </div>
          )}

          {/* Sliders de ajuste fino */}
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

          {/* 3 tarjetas de impacto inmediato */}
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

      {/* Franja de Ruta Preventiva Óptima (funciona en modo normal y en radar oscuro) */}
      {rutaActiva && tieneParadasRuta && (
        <div
          className={`space-y-2.5 border-t px-3.5 py-3 ${
            escenario.activo
              ? "border-sky-500/30 bg-sky-950/35 text-white"
              : "border-blue-200 bg-blue-50/70 text-slate-900"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 font-bold">
                <Route
                  className={`h-3.5 w-3.5 ${
                    escenario.activo ? "text-sky-300" : "text-brand"
                  }`}
                  aria-hidden="true"
                />
                Ruta preventiva óptima
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-2xs font-semibold ${
                  escenario.activo
                    ? "bg-sky-500/20 text-sky-200"
                    : "bg-blue-100 text-brand"
                }`}
              >
                {ruta.paradas.length} paradas · {ruta.distanciaTotalKm.toFixed(1).replace(".", ",")} km · ~{ruta.tiempoTotalEstimadoMin} min
              </span>
              {ruta.ahorroKm > 0 && (
                <span
                  className={`rounded-full px-2 py-0.5 text-2xs font-bold ${
                    escenario.activo
                      ? "bg-emerald-500/20 text-emerald-300"
                      : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  −{ruta.ahorroKm.toFixed(1).replace(".", ",")} km vs. orden de llegada
                </span>
              )}
            </div>

            {ruta.urlGoogleMaps && (
              <a
                href={ruta.urlGoogleMaps}
                target="_blank"
                rel="noopener noreferrer"
                className={`inline-flex min-h-8 items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                  escenario.activo
                    ? "bg-sky-400 text-slate-950 hover:bg-sky-300"
                    : "bg-brand text-white hover:bg-brand-hover"
                }`}
              >
                <Navigation className="h-3.5 w-3.5" aria-hidden="true" />
                Abrir ruta en Google Maps
              </a>
            )}
          </div>

          <ol className="flex flex-wrap items-center gap-1.5">
            {ruta.paradas.map((parada, idx) => (
              <li key={parada.ticket.id} className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => onSelectTicketRuta?.(parada.ticket)}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-2xs font-semibold transition ${
                    escenario.activo
                      ? "border-slate-700 bg-slate-800/90 text-slate-100 hover:border-sky-400 hover:bg-slate-800"
                      : "border-blue-200 bg-white text-slate-800 hover:border-brand hover:bg-blue-50"
                  }`}
                >
                  <span
                    className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-extrabold text-white ${
                      parada.nivelEfectivo === "critico"
                        ? "bg-riesgo-critico"
                        : parada.nivelEfectivo === "medio"
                          ? "bg-riesgo-medio"
                          : "bg-riesgo-bajo"
                    }`}
                  >
                    {parada.orden}
                  </span>
                  <span className="max-w-40 truncate">
                    #{parada.ticket.id} ·{" "}
                    {(parada.ticket.direccion ?? "").split(",")[0] ||
                      `Ticket #${parada.ticket.id}`}
                  </span>
                </button>
                {idx < ruta.paradas.length - 1 && (
                  <span
                    aria-hidden="true"
                    className={
                      escenario.activo ? "text-sky-400" : "text-slate-400"
                    }
                  >
                    →
                  </span>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
