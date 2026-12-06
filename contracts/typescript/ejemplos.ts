/**
 * Mocks tipados importados directamente desde `contracts/ejemplos/*.json`.
 *
 * Estrategia de verificación (sin dependencias en runtime):
 * 1. En compilación (`tsc`): al importar archivos JSON con `resolveJsonModule`,
 *    TypeScript conserva la forma exacta (claves, `null`, `boolean`, `number`, `string`),
 *    pero ensancha los literales (`"critico"` -> `string`, `72` -> `number`).
 *    Los tipos `JsonEnsanchado<T>` + `SinClavesExtra<Actual, Esperado>` hacen que `tsc`
 *    falle si falta algún campo requerido, cambia un tipo primitivo/null o sobra una clave
 *    (`additionalProperties: false`).
 * 2. En runtime: las funciones `validar*` verifican los valores de enums, constantes
 *    (`fuente: "open-meteo"`, `horizonte_h: 72`) y rangos numéricos del schema antes de
 *    estrechar el tipo al contrato exacto.
 */

import analisisVisionMistralJson from "../ejemplos/analisis_vision_mistral.json";
import perfilVecinoJson from "../ejemplos/perfil_vecino.json";
import ticketBajoJson from "../ejemplos/ticket_bajo.json";
import ticketCriticoJson from "../ejemplos/ticket_critico.json";
import ticketDescartadoJson from "../ejemplos/ticket_descartado.json";
import ticketPublicoJson from "../ejemplos/ticket_publico.json";
import ticketRecibidoJson from "../ejemplos/ticket_recibido.json";

import {
  CONTACTOS,
  ESTADOS_TICKET,
  FOLLAJES,
  INDICES_FOTOGRAMA,
  INSIGNIAS_CODIGOS,
  JURISDICCIONES,
  NIVELES_RIESGO,
  TIPOS_EVENTO_PUNTOS,
  TIPOS_LINEA,
  type AnalisisVision,
  type Clima,
  type EventoPuntos,
  type IndiceFotograma,
  type Insignia,
  type PerfilVecino,
  type RiesgoDetalle,
  type Ticket,
  type TicketPublico,
  type VerificacionDespeje,
} from "./contrato";

// ---------------------------------------------------------------------------
// Tipos auxiliares para verificar la forma exacta de los JSON en compilación
// ---------------------------------------------------------------------------

/** Representación de `T` tal como la infiere TypeScript al importar un `.json`. */
type JsonEnsanchado<T> = T extends string
  ? string
  : T extends number
    ? number
    : T extends boolean
      ? boolean
      : T extends null
        ? null
        : T extends readonly (infer U)[]
          ? readonly JsonEnsanchado<U>[]
          : T extends object
            ? { [K in keyof T]: JsonEnsanchado<T[K]> }
            : T;

/** Rechaza en compilación cualquier propiedad extra (espejo de `additionalProperties: false`). */
type SinClavesExtra<Actual, Esperado> = Actual extends null | string | number | boolean
  ? Actual extends Esperado
    ? Actual
    : Esperado
  : Actual extends object
    ? Extract<Esperado, object> extends never
      ? Esperado
      : {
          [K in keyof Actual]: K extends keyof Extract<Esperado, object>
            ? SinClavesExtra<Actual[K], Extract<Esperado, object>[K]>
            : never;
        }
    : Esperado;

type FormaJsonExacta<Actual, Esperado> = JsonEnsanchado<Esperado> &
  SinClavesExtra<Actual, JsonEnsanchado<Esperado>>;

// ---------------------------------------------------------------------------
// Validadores en runtime (estrechan literales ensanchados por el import JSON)
// ---------------------------------------------------------------------------

function exigirEnum<const T extends readonly string[]>(
  valor: string,
  permitidos: T,
  campo: string,
): T[number] {
  if (!(permitidos as readonly string[]).includes(valor)) {
    throw new Error(
      `Valor inválido en "${campo}": "${valor}". Esperado: ${permitidos.join(", ")}`,
    );
  }
  return valor as T[number];
}

function exigirNumeroEnRango(
  valor: number,
  min: number,
  max: number,
  campo: string,
  entero = false,
): number {
  if (!Number.isFinite(valor) || valor < min || valor > max) {
    throw new Error(
      `Valor fuera de rango en "${campo}": ${valor} (esperado [${min}, ${max}])`,
    );
  }
  if (entero && !Number.isInteger(valor)) {
    throw new Error(`Valor inválido en "${campo}": ${valor} debe ser entero`);
  }
  return valor;
}

function exigirTelefono(valor: string): string {
  if (!/^\+[1-9][0-9]{7,14}$/.test(valor)) {
    throw new Error(`Valor inválido en "reporter_phone": "${valor}" (esperado E.164)`);
  }
  return valor;
}

function exigirIndiceFotograma(valor: number): IndiceFotograma {
  if (!(INDICES_FOTOGRAMA as readonly number[]).includes(valor)) {
    throw new Error(
      `Valor inválido en "fotograma_principal": ${valor}. Esperado: 0, 1 o 2`,
    );
  }
  return valor as IndiceFotograma;
}

function validarAnalisisVision(
  raw: JsonEnsanchado<AnalisisVision>,
): AnalisisVision {
  if (raw.descripcion.length < 1 || raw.descripcion.length > 200) {
    throw new Error(
      `Longitud inválida en "descripcion": ${raw.descripcion.length} (esperado 1..200)`,
    );
  }
  return {
    escena_valida: raw.escena_valida,
    contacto: exigirEnum(raw.contacto, CONTACTOS, "analisis.contacto"),
    tipo_linea: exigirEnum(raw.tipo_linea, TIPOS_LINEA, "analisis.tipo_linea"),
    follaje: exigirEnum(raw.follaje, FOLLAJES, "analisis.follaje"),
    confianza: exigirNumeroEnRango(raw.confianza, 0, 1, "analisis.confianza"),
    descripcion: raw.descripcion,
    fotograma_principal: exigirIndiceFotograma(raw.fotograma_principal),
  };
}

function validarVerificacionDespeje(
  raw: JsonEnsanchado<VerificacionDespeje>,
): VerificacionDespeje {
  if (raw.descripcion.length < 1 || raw.descripcion.length > 200) {
    throw new Error(
      `Longitud inválida en "verificacion.descripcion": ${raw.descripcion.length} (esperado 1..200)`,
    );
  }
  return {
    despejado: raw.despejado,
    confianza: exigirNumeroEnRango(raw.confianza, 0, 1, "verificacion.confianza"),
    descripcion: raw.descripcion,
  };
}

function validarClima(raw: JsonEnsanchado<Clima>): Clima {
  if (raw.fuente !== "open-meteo") {
    throw new Error(`Valor inválido en "clima.fuente": "${raw.fuente}"`);
  }
  if (raw.horizonte_h !== 72) {
    throw new Error(`Valor inválido en "clima.horizonte_h": ${raw.horizonte_h}`);
  }
  return {
    fuente: "open-meteo",
    horizonte_h: 72,
    rafaga_max_kmh: exigirNumeroEnRango(
      raw.rafaga_max_kmh,
      0,
      Number.POSITIVE_INFINITY,
      "clima.rafaga_max_kmh",
    ),
    hora_rafaga_max: raw.hora_rafaga_max,
    precipitacion_total_mm: exigirNumeroEnRango(
      raw.precipitacion_total_mm,
      0,
      Number.POSITIVE_INFINITY,
      "clima.precipitacion_total_mm",
    ),
    consultado_en: raw.consultado_en,
  };
}

function validarRiesgoDetalle(
  raw: JsonEnsanchado<RiesgoDetalle>,
): RiesgoDetalle {
  return {
    puntaje_visual: exigirNumeroEnRango(
      raw.puntaje_visual,
      0,
      Number.POSITIVE_INFINITY,
      "riesgo_detalle.puntaje_visual",
    ),
    factor_viento: exigirNumeroEnRango(
      raw.factor_viento,
      0,
      Number.POSITIVE_INFINITY,
      "riesgo_detalle.factor_viento",
    ),
    factor_lluvia: exigirNumeroEnRango(
      raw.factor_lluvia,
      0,
      Number.POSITIVE_INFINITY,
      "riesgo_detalle.factor_lluvia",
    ),
    indice: exigirNumeroEnRango(
      raw.indice,
      0,
      Number.POSITIVE_INFINITY,
      "riesgo_detalle.indice",
    ),
    nivel: exigirEnum(raw.nivel, NIVELES_RIESGO, "riesgo_detalle.nivel"),
  };
}

function validarTicket(raw: JsonEnsanchado<Ticket>): Ticket {
  return {
    id: exigirNumeroEnRango(raw.id, 1, Number.MAX_SAFE_INTEGER, "id", true),
    reporter_phone: exigirTelefono(raw.reporter_phone),
    lat: exigirNumeroEnRango(raw.lat, -90, 90, "lat"),
    lng: exigirNumeroEnRango(raw.lng, -180, 180, "lng"),
    direccion: raw.direccion,
    comuna_id:
      raw.comuna_id === null
        ? null
        : exigirNumeroEnRango(
            raw.comuna_id,
            Number.MIN_SAFE_INTEGER,
            Number.MAX_SAFE_INTEGER,
            "comuna_id",
            true,
          ),
    estado: exigirEnum(raw.estado, ESTADOS_TICKET, "estado"),
    riesgo:
      raw.riesgo === null
        ? null
        : exigirEnum(raw.riesgo, NIVELES_RIESGO, "riesgo"),
    riesgo_detalle:
      raw.riesgo_detalle === null
        ? null
        : validarRiesgoDetalle(raw.riesgo_detalle),
    jurisdiccion:
      raw.jurisdiccion === null
        ? null
        : exigirEnum(raw.jurisdiccion, JURISDICCIONES, "jurisdiccion"),
    analisis:
      raw.analisis === null ? null : validarAnalisisVision(raw.analisis),
    clima: raw.clima === null ? null : validarClima(raw.clima),
    empresa_id:
      raw.empresa_id === null
        ? null
        : exigirNumeroEnRango(
            raw.empresa_id,
            Number.MIN_SAFE_INTEGER,
            Number.MAX_SAFE_INTEGER,
            "empresa_id",
            true,
          ),
    foto_antes_url: raw.foto_antes_url,
    foto_despues_url: raw.foto_despues_url,
    oficio_url: raw.oficio_url,
    created_at: raw.created_at,
    updated_at: raw.updated_at,
    closed_at: raw.closed_at ?? null,
    verificacion:
      raw.verificacion == null
        ? null
        : validarVerificacionDespeje(raw.verificacion),
  };
}

function validarTicketPublico(
  raw: JsonEnsanchado<TicketPublico>,
): TicketPublico {
  return {
    id: exigirNumeroEnRango(raw.id, 1, Number.MAX_SAFE_INTEGER, "id", true),
    estado: exigirEnum(raw.estado, ESTADOS_TICKET, "estado"),
    riesgo:
      raw.riesgo === null
        ? null
        : exigirEnum(raw.riesgo, NIVELES_RIESGO, "riesgo"),
    direccion: raw.direccion,
    lat: exigirNumeroEnRango(raw.lat, -90, 90, "lat"),
    lng: exigirNumeroEnRango(raw.lng, -180, 180, "lng"),
    foto_antes_url: raw.foto_antes_url,
    foto_despues_url: raw.foto_despues_url,
    oficio_url: raw.oficio_url,
    created_at: raw.created_at,
    updated_at: raw.updated_at,
    verificacion:
      raw.verificacion == null
        ? null
        : validarVerificacionDespeje(raw.verificacion),
    puntos_otorgados:
      raw.puntos_otorgados === null
        ? null
        : exigirNumeroEnRango(
            raw.puntos_otorgados,
            0,
            Number.MAX_SAFE_INTEGER,
            "puntos_otorgados",
            true,
          ),
  };
}

function validarInsignia(raw: JsonEnsanchado<Insignia>): Insignia {
  return {
    codigo: exigirEnum(raw.codigo, INSIGNIAS_CODIGOS, "insignia.codigo"),
    desbloqueada: raw.desbloqueada,
    detalle: raw.detalle,
  };
}

function validarEventoPuntos(
  raw: JsonEnsanchado<EventoPuntos>,
): EventoPuntos {
  return {
    ticket_id: exigirNumeroEnRango(
      raw.ticket_id,
      1,
      Number.MAX_SAFE_INTEGER,
      "evento_puntos.ticket_id",
      true,
    ),
    tipo: exigirEnum(raw.tipo, TIPOS_EVENTO_PUNTOS, "evento_puntos.tipo"),
    descripcion: raw.descripcion,
    puntos: exigirNumeroEnRango(
      raw.puntos,
      0,
      Number.MAX_SAFE_INTEGER,
      "evento_puntos.puntos",
      true,
    ),
    created_at: raw.created_at,
  };
}

function validarPerfilVecino(
  raw: JsonEnsanchado<PerfilVecino>,
): PerfilVecino {
  return {
    alias: raw.alias,
    comuna: raw.comuna,
    puntos: exigirNumeroEnRango(
      raw.puntos,
      0,
      Number.MAX_SAFE_INTEGER,
      "perfil_vecino.puntos",
      true,
    ),
    nivel: raw.nivel,
    siguiente_nivel: raw.siguiente_nivel,
    puntos_para_siguiente: exigirNumeroEnRango(
      raw.puntos_para_siguiente,
      0,
      Number.MAX_SAFE_INTEGER,
      "perfil_vecino.puntos_para_siguiente",
      true,
    ),
    insignias: raw.insignias.map(validarInsignia),
    historial: raw.historial.map(validarEventoPuntos),
  };
}

// ---------------------------------------------------------------------------
// Ejemplos exportados para mocks del frontend
// ---------------------------------------------------------------------------

export const analisisVisionMistral: AnalisisVision = validarAnalisisVision(
  analisisVisionMistralJson satisfies FormaJsonExacta<
    typeof analisisVisionMistralJson,
    AnalisisVision
  >,
);

export const ticketCritico: Ticket = validarTicket(
  ticketCriticoJson satisfies FormaJsonExacta<
    typeof ticketCriticoJson,
    Ticket
  >,
);

export const ticketBajo: Ticket = validarTicket(
  ticketBajoJson satisfies FormaJsonExacta<typeof ticketBajoJson, Ticket>,
);

export const ticketRecibido: Ticket = validarTicket(
  ticketRecibidoJson satisfies FormaJsonExacta<
    typeof ticketRecibidoJson,
    Ticket
  >,
);

/** Video inválido (escena_valida=false): sirve para mockear el estado de error. */
export const ticketDescartado: Ticket = validarTicket(
  ticketDescartadoJson satisfies FormaJsonExacta<
    typeof ticketDescartadoJson,
    Ticket
  >,
);

export const ticketPublico: TicketPublico = validarTicketPublico(
  ticketPublicoJson satisfies FormaJsonExacta<
    typeof ticketPublicoJson,
    TicketPublico
  >,
);

export const perfilVecino: PerfilVecino = validarPerfilVecino(
  perfilVecinoJson satisfies FormaJsonExacta<
    typeof perfilVecinoJson,
    PerfilVecino
  >,
);

/** Colección de tickets completos de ejemplo para poblar vistas del dashboard. */
export const ticketsEjemplo: readonly Ticket[] = [
  ticketCritico,
  ticketBajo,
  ticketRecibido,
  ticketDescartado,
];
