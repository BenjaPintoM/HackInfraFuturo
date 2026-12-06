/**
 * Motor determinista del Simulador de Temporal ("Modo Tormenta").
 *
 * Replica exactamente las tablas y umbrales de `backend/app/ia/riesgo.py`:
 *   índice = puntaje_visual × factor_viento × factor_lluvia
 *
 * Opera 100 % en el cliente sin mutar tickets ni escribir en Supabase.
 */

import type {
  Contacto,
  Follaje,
  NivelRiesgo,
  Ticket,
} from "@/contracts/typescript/contrato";

const BASE_CONTACTO: Record<Contacto, number> = {
  contacto: 0.8,
  cerca: 0.5,
  despejado: 0.2,
};

const AJUSTE_FOLLAJE: Record<Follaje, number> = {
  denso: 0.1,
  moderado: 0.05,
  ralo: 0.0,
};

const UMBRALES_VIENTO: ReadonlyArray<readonly [number, number]> = [
  [70, 2.0],
  [50, 1.6],
  [30, 1.2],
  [0, 1.0],
];

const UMBRALES_LLUVIA: ReadonlyArray<readonly [number, number]> = [
  [20, 1.2],
  [5, 1.1],
  [0, 1.0],
];

const SEVERIDAD: Record<NivelRiesgo, number> = {
  bajo: 0,
  medio: 1,
  critico: 2,
};

export const UMBRAL_MEDIO = 0.5;
export const UMBRAL_CRITICO = 1.0;

/** Referencia conservadora de clientes urbanos asociados a un tramo de red protegido. */
export const HOGARES_REF_POR_PUNTO = 180;

export type PresetTemporalId = "actual" | "frente" | "ago2024" | "personalizado";

export interface EscenarioTemporal {
  activo: boolean;
  preset: PresetTemporalId;
  rafagaKmh: number;
  lluviaMm: number;
}

export interface PresetTemporal {
  id: Exclude<PresetTemporalId, "personalizado">;
  etiqueta: string;
  subtitulo: string;
  rafagaKmh: number;
  lluviaMm: number;
  activo: boolean;
}

export const PRESETS_TEMPORAL: readonly PresetTemporal[] = [
  {
    id: "actual",
    etiqueta: "Pronóstico real",
    subtitulo: "Open-Meteo 72 h",
    rafagaKmh: 25,
    lluviaMm: 0,
    activo: false,
  },
  {
    id: "frente",
    etiqueta: "Frente 55 km/h",
    subtitulo: "55 km/h · 12 mm",
    rafagaKmh: 55,
    lluviaMm: 12,
    activo: true,
  },
  {
    id: "ago2024",
    etiqueta: "Temporal Ago-2024",
    subtitulo: "85 km/h · 35 mm",
    rafagaKmh: 85,
    lluviaMm: 35,
    activo: true,
  },
];

export const ESCENARIO_REAL: EscenarioTemporal = {
  activo: false,
  preset: "actual",
  rafagaKmh: 25,
  lluviaMm: 0,
};

export const ESCENARIO_AGO2024: EscenarioTemporal = {
  activo: true,
  preset: "ago2024",
  rafagaKmh: 85,
  lluviaMm: 35,
};

export interface PasoFrente72h {
  hora: number;
  etiqueta: string;
  rafagaKmh: number;
  lluviaMm: number;
}

/** Curva progresiva de 72 h para la animación en vivo del frente (de calma a pico Ago-2024). */
export const PASOS_FRENTE_72H: readonly PasoFrente72h[] = [
  { hora: 0, etiqueta: "H+0 · Calma", rafagaKmh: 18, lluviaMm: 0 },
  { hora: 8, etiqueta: "H+8 · Brisa", rafagaKmh: 24, lluviaMm: 0 },
  { hora: 16, etiqueta: "H+16 · Ingresa frente", rafagaKmh: 32, lluviaMm: 4 },
  { hora: 24, etiqueta: "H+24 · Viento moderado", rafagaKmh: 42, lluviaMm: 8 },
  { hora: 32, etiqueta: "H+32 · Frente activo", rafagaKmh: 52, lluviaMm: 14 },
  { hora: 40, etiqueta: "H+40 · Ráfagas fuertes", rafagaKmh: 62, lluviaMm: 20 },
  { hora: 48, etiqueta: "H+48 · Temporal severo", rafagaKmh: 72, lluviaMm: 26 },
  { hora: 56, etiqueta: "H+56 · Intensificación", rafagaKmh: 80, lluviaMm: 32 },
  { hora: 64, etiqueta: "H+64 · Pico Ago-2024", rafagaKmh: 85, lluviaMm: 35 },
  { hora: 72, etiqueta: "H+72 · Pico sostenido", rafagaKmh: 85, lluviaMm: 35 },
];

export interface EvaluacionTemporal {
  ticketId: number;
  puntajeVisual: number | null;
  nivelBase: NivelRiesgo | null;
  nivelSimulado: NivelRiesgo | null;
  indiceBase: number | null;
  indiceSimulado: number | null;
  factorViento: number;
  factorLluvia: number;
  /** Ticket abierto cuyo nivel empeoró respecto a la evaluación actual. */
  escalo: boolean;
  /** Ticket abierto que no era crítico y ahora pasa a crítico. */
  nuevoCritico: boolean;
  /** Ticket abierto que resulta crítico bajo el escenario simulado. */
  criticoActivo: boolean;
  /** Ticket ya cerrado que habría sido crítico ante este temporal (evitado por poda previa). */
  protegidoPorPoda: boolean;
}

export interface ResumenSimulacion {
  factorViento: number;
  factorLluvia: number;
  multiplicador: number;
  criticosActuales: number;
  criticosSimulados: number;
  nuevosCriticos: number;
  escalados: number;
  protegidosEnTemporal: number;
  totalCerrados: number;
  hogaresProtegidosEst: number;
}

export function factorViento(rafagaKmh: number): number {
  for (const [minimo, factor] of UMBRALES_VIENTO) {
    if (rafagaKmh >= minimo) return factor;
  }
  return 1.0;
}

export function factorLluvia(precipitacionMm: number): number {
  for (const [minimo, factor] of UMBRALES_LLUVIA) {
    if (precipitacionMm >= minimo) return factor;
  }
  return 1.0;
}

export function clasificarNivel(indice: number): NivelRiesgo {
  if (indice >= UMBRAL_CRITICO) return "critico";
  if (indice >= UMBRAL_MEDIO) return "medio";
  return "bajo";
}

function redondear2(n: number): number {
  return Math.round(n * 100) / 100;
}

/**
 * Obtiene el puntaje visual base del ticket.
 * Prioriza `riesgo_detalle.puntaje_visual`; si falta (tickets antiguos/seed),
 * lo reconstruye desde `analisis` o con un respaldo conservador según `riesgo`.
 */
export function obtenerPuntajeVisual(ticket: Ticket): number | null {
  if (ticket.estado === "descartado") return null;
  if (
    ticket.riesgo_detalle &&
    typeof ticket.riesgo_detalle.puntaje_visual === "number"
  ) {
    return ticket.riesgo_detalle.puntaje_visual;
  }
  if (ticket.analisis?.escena_valida) {
    return redondear2(
      BASE_CONTACTO[ticket.analisis.contacto] +
        AJUSTE_FOLLAJE[ticket.analisis.follaje]
    );
  }
  if (ticket.riesgo === "critico") return 0.85;
  if (ticket.riesgo === "medio") return 0.55;
  if (ticket.riesgo === "bajo") return 0.25;
  return null;
}

export function evaluarTicketEnTemporal(
  ticket: Ticket,
  escenario: EscenarioTemporal
): EvaluacionTemporal {
  const puntajeVisual = obtenerPuntajeVisual(ticket);
  const nivelBase = ticket.riesgo;
  const indiceBase = ticket.riesgo_detalle?.indice ?? null;

  if (!escenario.activo || puntajeVisual === null) {
    const abierto =
      ticket.estado !== "cerrado" && ticket.estado !== "descartado";
    return {
      ticketId: ticket.id,
      puntajeVisual,
      nivelBase,
      nivelSimulado: nivelBase,
      indiceBase,
      indiceSimulado: indiceBase,
      factorViento: ticket.riesgo_detalle?.factor_viento ?? 1.0,
      factorLluvia: ticket.riesgo_detalle?.factor_lluvia ?? 1.0,
      escalo: false,
      nuevoCritico: false,
      criticoActivo: abierto && nivelBase === "critico",
      protegidoPorPoda: false,
    };
  }

  const fv = factorViento(escenario.rafagaKmh);
  const fl = factorLluvia(escenario.lluviaMm);
  const indiceSimulado = redondear2(puntajeVisual * fv * fl);
  const nivelSimulado = clasificarNivel(indiceSimulado);

  const esCerrado = ticket.estado === "cerrado";
  const esAbierto = !esCerrado && ticket.estado !== "descartado";

  const escalo =
    esAbierto &&
    nivelBase !== null &&
    SEVERIDAD[nivelSimulado] > SEVERIDAD[nivelBase];
  const nuevoCritico =
    esAbierto && nivelBase !== "critico" && nivelSimulado === "critico";
  const criticoActivo = esAbierto && nivelSimulado === "critico";
  const protegidoPorPoda = esCerrado && nivelSimulado === "critico";

  return {
    ticketId: ticket.id,
    puntajeVisual,
    nivelBase,
    nivelSimulado,
    indiceBase,
    indiceSimulado,
    factorViento: fv,
    factorLluvia: fl,
    escalo,
    nuevoCritico,
    criticoActivo,
    protegidoPorPoda,
  };
}

export function resumirSimulacion(
  tickets: Ticket[],
  evaluaciones: Map<number, EvaluacionTemporal>,
  escenario: EscenarioTemporal
): ResumenSimulacion {
  const fv = factorViento(escenario.rafagaKmh);
  const fl = factorLluvia(escenario.lluviaMm);

  let criticosActuales = 0;
  let criticosSimulados = 0;
  let nuevosCriticos = 0;
  let escalados = 0;
  let protegidosEnTemporal = 0;
  let totalCerrados = 0;

  for (const t of tickets) {
    if (t.estado === "cerrado") totalCerrados += 1;
    const abierto = t.estado !== "cerrado" && t.estado !== "descartado";
    if (abierto && t.riesgo === "critico") criticosActuales += 1;

    const ev = evaluaciones.get(t.id);
    if (!ev) continue;
    if (ev.criticoActivo) criticosSimulados += 1;
    if (ev.nuevoCritico) nuevosCriticos += 1;
    if (ev.escalo) escalados += 1;
    if (ev.protegidoPorPoda) protegidosEnTemporal += 1;
  }

  return {
    factorViento: fv,
    factorLluvia: fl,
    multiplicador: redondear2(fv * fl),
    criticosActuales,
    criticosSimulados,
    nuevosCriticos,
    escalados,
    protegidosEnTemporal,
    totalCerrados,
    hogaresProtegidosEst: protegidosEnTemporal * HOGARES_REF_POR_PUNTO,
  };
}

export function formatearDecimalCl(valor: number): string {
  return valor.toFixed(2).replace(".", ",");
}
