/**
 * Contrato compartido GuardaRed v1 (TypeScript).
 *
 * Fuente de verdad: `contracts/contrato.schema.json`.
 * Sin dependencias en runtime; pensado para Next.js (frontend) y mocks tipados.
 */

// ---------------------------------------------------------------------------
// Enums (derivados de arreglos `as const` para reutilizarlos en UI y validación)
// ---------------------------------------------------------------------------

/** Estados posibles de un ticket en la máquina de estados. */
export const ESTADOS_TICKET = [
  "recibido",
  "analizado",
  "aprobado",
  "despachado",
  "cerrado",
  "descartado",
] as const;
export type EstadoTicket = (typeof ESTADOS_TICKET)[number];

/** Relación observada entre la vegetación y el tendido eléctrico. */
export const CONTACTOS = ["contacto", "cerca", "despejado"] as const;
export type Contacto = (typeof CONTACTOS)[number];

/** Tipo de tendido observado en los fotogramas. */
export const TIPOS_LINEA = [
  "media_tension",
  "baja_tension",
  "telecomunicaciones",
  "desconocida",
] as const;
export type TipoLinea = (typeof TIPOS_LINEA)[number];

/** Densidad de la vegetación cercana al tendido. */
export const FOLLAJES = ["denso", "moderado", "ralo"] as const;
export type Follaje = (typeof FOLLAJES)[number];

/** Nivel de riesgo calculado por la fórmula determinista. */
export const NIVELES_RIESGO = ["bajo", "medio", "critico"] as const;
export type NivelRiesgo = (typeof NIVELES_RIESGO)[number];

/** Responsable de la intervención: cuadrilla municipal o contratista eléctrica. */
export const JURISDICCIONES = ["municipal", "electrica"] as const;
export type Jurisdiccion = (typeof JURISDICCIONES)[number];

/** Códigos de insignia del sistema de gamificación ciudadana (#61). */
export const INSIGNIAS_CODIGOS = [
  "primer_reporte",
  "primer_reporte_critico",
  "previsor",
  "podas_logradas",
] as const;
export type InsigniaCodigo = (typeof INSIGNIAS_CODIGOS)[number];

/** Tipos de evento del ledger de puntos (#61). */
export const TIPOS_EVENTO_PUNTOS = [
  "reporte_aceptado",
  "bono_riesgo_medio",
  "bono_riesgo_critico",
  "co_reporte",
  "poda_verificada",
] as const;
export type TipoEventoPuntos = (typeof TIPOS_EVENTO_PUNTOS)[number];

/** Índices válidos (0 a 2) de los 3 fotogramas más nítidos extraídos del video. */
export const INDICES_FOTOGRAMA = [0, 1, 2] as const;
export type IndiceFotograma = (typeof INDICES_FOTOGRAMA)[number];

// ---------------------------------------------------------------------------
// Modelos principales (espejo exacto de `$defs` en `contrato.schema.json`)
// ---------------------------------------------------------------------------

/**
 * Salida estructurada del modelo de visión (Mistral) sobre los 3 fotogramas
 * más nítidos. Se almacena tal cual en `tickets.analisis`.
 */
export interface AnalisisVision {
  /** `false` si no se ven a la vez vegetación y cables; pasa el ticket a `descartado`. */
  escena_valida: boolean;
  contacto: Contacto;
  tipo_linea: TipoLinea;
  follaje: Follaje;
  /** Confianza del modelo en `contacto`, en el rango [0, 1]. */
  confianza: number;
  /** Una frase en español (1 a 200 caracteres) para el dashboard y el oficio. */
  descripcion: string;
  /** Índice (0-2) del fotograma principal que se sube como `foto_antes_url`. */
  fotograma_principal: IndiceFotograma;
}

/** Comparación antes/después de la poda (#14). Cierra el ticket si `despejado` y confiable. */
export interface VerificacionDespeje {
  /** `true` si ninguna rama toca el cable ni queda a menos de ~1 m (poda realizada). */
  despejado: boolean;
  /** Confianza del modelo en `despejado`, en el rango [0, 1]. */
  confianza: number;
  /** Una frase en español (1 a 200 caracteres) para la cuadrilla y el dashboard. */
  descripcion: string;
}

/**
 * Resumen del pronóstico de Open-Meteo para las próximas 72 h en la coordenada
 * del ticket. Se almacena en `tickets.clima`.
 */
export interface Clima {
  fuente: "open-meteo";
  horizonte_h: 72;
  rafaga_max_kmh: number;
  /** Fecha-hora ISO 8601 de la ráfaga máxima pronosticada. */
  hora_rafaga_max: string;
  precipitacion_total_mm: number;
  /** Fecha-hora ISO 8601 en que se consultó Open-Meteo. */
  consultado_en: string;
}

/**
 * Desglose explicable del índice de riesgo (`puntaje_visual × factor_viento × factor_lluvia`).
 * Se almacena en `tickets.riesgo_detalle`.
 */
export interface RiesgoDetalle {
  puntaje_visual: number;
  factor_viento: number;
  factor_lluvia: number;
  indice: number;
  nivel: NivelRiesgo;
}

/**
 * Fila de la tabla `tickets` tal como la lee el dashboard (Supabase select/Realtime).
 * Los campos calculados por el pipeline de IA permanecen en `null` hasta `analizado`.
 */
export interface Ticket {
  id: number;
  /** Teléfono en formato E.164 sin el prefijo `whatsapp:` (ej. `+56912345678`). */
  reporter_phone: string;
  lat: number;
  lng: number;
  /** Dirección legible confirmada vía Nominatim. */
  direccion: string | null;
  comuna_id: number | null;
  estado: EstadoTicket;
  riesgo: NivelRiesgo | null;
  riesgo_detalle: RiesgoDetalle | null;
  jurisdiccion: Jurisdiccion | null;
  analisis: AnalisisVision | null;
  clima: Clima | null;
  empresa_id: number | null;
  foto_antes_url: string | null;
  foto_despues_url: string | null;
  oficio_url: string | null;
  /** Fecha-hora ISO 8601 de creación. */
  created_at: string;
  /** Fecha-hora ISO 8601 de última actualización. */
  updated_at: string;
  /** Fecha-hora ISO 8601 de cierre del ticket. */
  closed_at: string | null;
  /** Última verificación de la foto del después; `null` sin foto o mientras se verifica. */
  verificacion: VerificacionDespeje | null;
}

/**
 * Respuesta de `GET /api/tickets/{id}/publico` para la página de seguimiento.
 * Nunca expone datos personales del vecino ni el análisis completo.
 */
export interface TicketPublico {
  id: number;
  estado: EstadoTicket;
  riesgo: NivelRiesgo | null;
  direccion: string | null;
  lat: number;
  lng: number;
  foto_antes_url: string | null;
  foto_despues_url: string | null;
  oficio_url: string | null;
  /** Fecha-hora ISO 8601 de creación. */
  created_at: string;
  /** Fecha-hora ISO 8601 de última actualización. */
  updated_at: string;
  /** Última verificación de la foto del después (sin datos personales). */
  verificacion: VerificacionDespeje | null;
  /** Total de puntos otorgados al vecino por este reporte (null si aún no suma puntos). */
  puntos_otorgados: number | null;
}

/** Estado de una insignia en el perfil vecinal (#61). */
export interface Insignia {
  codigo: InsigniaCodigo;
  desbloqueada: boolean;
  /** Texto de progreso o contexto (ej. "Ráfaga de 60 km/h" o "2 de 3 podas"). */
  detalle: string | null;
}

/** Registro del ledger de puntos mostrado en el historial del perfil vecinal (#61). */
export interface EventoPuntos {
  ticket_id: number;
  tipo: TipoEventoPuntos;
  descripcion: string;
  puntos: number;
  /** Fecha-hora ISO 8601 en que se otorgaron los puntos. */
  created_at: string;
}

/** Fila pública de `GET /api/vecinos/ranking` (solo alias, sin teléfono, #61). */
export interface FilaRanking {
  posicion: number;
  alias: string;
  nivel: string;
  puntos: number;
}

/** Respuesta de `GET /api/vecinos/perfil/{token}`. Nunca expone el teléfono (#61). */
export interface PerfilVecino {
  alias: string;
  comuna: string | null;
  puntos: number;
  nivel: string;
  siguiente_nivel: string | null;
  puntos_para_siguiente: number;
  insignias: Insignia[];
  historial: EventoPuntos[];
}

// ---------------------------------------------------------------------------
// Máquina de estados
// ---------------------------------------------------------------------------

/**
 * Transiciones válidas por estado:
 * - `recibido → analizado | descartado` (sistema: pipeline IA; descartado si `escena_valida=false` o falla tras 1 reintento)
 * - `analizado → aprobado` (admin_municipal: botón "Aprobar despacho")
 * - `aprobado → despachado` (jefe_cuadrilla: tool `aceptar_orden` en llamada de voz)
 * - `despachado → cerrado` (sistema: IA verifica foto del después; si la rechaza sigue en `despachado`)
 * - `cerrado` y `descartado` son estados terminales.
 */
export const TRANSICIONES: Record<EstadoTicket, readonly EstadoTicket[]> = {
  recibido: ["analizado", "descartado"],
  analizado: ["aprobado"],
  aprobado: ["despachado"],
  despachado: ["cerrado"],
  cerrado: [],
  descartado: [],
};

/** Indica si una transición de estado está permitida por la máquina de estados. */
export function puedeTransicionar(
  desde: EstadoTicket,
  hacia: EstadoTicket,
): boolean {
  return TRANSICIONES[desde].includes(hacia);
}

// ---------------------------------------------------------------------------
// Constantes de presentación (UI de seguimiento y mapa Leaflet)
// ---------------------------------------------------------------------------

/** Etiquetas legibles en español para cada estado en la UI de seguimiento. */
export const ETIQUETA_ESTADO: Record<EstadoTicket, string> = {
  recibido: "Reporte recibido",
  analizado: "Riesgo evaluado",
  aprobado: "Despacho aprobado",
  despachado: "Cuadrilla en camino",
  cerrado: "Resuelto",
  descartado: "Descartado",
};

/** Colores por nivel de riesgo para los marcadores de Leaflet (iguales a los tokens riesgo-* de la web). */
export const COLOR_RIESGO: Record<NivelRiesgo, string> = {
  bajo: "#15803d",
  medio: "#d97706",
  critico: "#dc2626",
};

/** Flujo feliz en orden (sin `descartado`) para la línea de tiempo de seguimiento. */
export const PASOS_SEGUIMIENTO = [
  "recibido",
  "analizado",
  "aprobado",
  "despachado",
  "cerrado",
] as const satisfies readonly EstadoTicket[];
