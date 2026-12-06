/**
 * Reglas de gamificación (issue #61). Única fuente de verdad en el frontend:
 * las usan /recompensas, /vecino/[token] y la barra de progreso.
 * Deben coincidir con app/services/gamificacion.py del backend.
 */

export const PUNTOS = {
  aceptado: 10,
  bonoMedio: 5,
  bonoCritico: 15,
  podaVerificada: 20,
  coReporte: 3,
  descartado: 0,
} as const;

export const LIMITE_DIARIO = 5;
export const DISTANCIA_CO_REPORTE_M = 30;
export const DIAS_CO_REPORTE = 7;
export const RAFAGA_PREVISOR_KMH = 50;
export const PODAS_PARA_INSIGNIA = 3;

export const NIVELES = [
  { nombre: "Vecino atento", desde: 0 },
  { nombre: "Vigía del barrio", desde: 50 },
  { nombre: "Guardián de la red", desde: 150 },
  { nombre: "GuardaRed de oro", desde: 400 },
] as const;

export type InsigniaCodigo =
  | "primer_reporte"
  | "primer_reporte_critico"
  | "previsor"
  | "podas_logradas";

export const INSIGNIAS: ReadonlyArray<{
  codigo: InsigniaCodigo;
  nombre: string;
  descripcion: string;
}> = [
  {
    codigo: "primer_reporte",
    nombre: "Primer reporte",
    descripcion: "Primer reporte validado",
  },
  {
    codigo: "primer_reporte_critico",
    nombre: "Primer reporte crítico",
    descripcion: "Primer reporte crítico",
  },
  {
    codigo: "podas_logradas",
    nombre: `${PODAS_PARA_INSIGNIA} podas logradas`,
    descripcion: `${PODAS_PARA_INSIGNIA} podas verificadas`,
  },
  {
    codigo: "previsor",
    nombre: "Previsor",
    descripcion: `Previsor por reportar antes de una ráfaga pronosticada sobre ${RAFAGA_PREVISOR_KMH} km/h`,
  },
];

export function formatearPuntos(n: number, conSigno = false): string {
  return `${conSigno && n > 0 ? "+" : ""}${n} pts`;
}

export type ProgresoNivel = {
  actual: string;
  siguiente: string | null;
  faltan: number;
  porcentaje: number;
};

export function progresoNivel(puntos: number): ProgresoNivel {
  let idx = 0;
  for (let i = 0; i < NIVELES.length; i++) {
    if (puntos >= NIVELES[i].desde) idx = i;
  }
  const actual = NIVELES[idx];
  const siguiente = NIVELES[idx + 1];
  if (!siguiente) {
    return { actual: actual.nombre, siguiente: null, faltan: 0, porcentaje: 100 };
  }
  const tramo = siguiente.desde - actual.desde;
  const avance = Math.round(((puntos - actual.desde) / tramo) * 100);
  return {
    actual: actual.nombre,
    siguiente: siguiente.nombre,
    faltan: siguiente.desde - puntos,
    porcentaje: Math.min(100, Math.max(0, avance)),
  };
}
