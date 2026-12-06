import type {
  EstadoTicket,
  VerificacionDespeje,
} from "@/contracts/typescript/contrato";

/** Debe coincidir con `UMBRAL_CONFIANZA` de backend/app/services/cierre.py. */
export const UMBRAL_CONFIANZA_VERIFICACION = 0.6;

export type EstadoVerificacion =
  | "sin_foto"
  | "en_verificacion"
  | "rechazada"
  | "verificada";

/** Estado de la foto del después, derivado del ticket (no es un estado del contrato). */
export function estadoVerificacion(t: {
  estado: EstadoTicket;
  foto_despues_url: string | null;
  verificacion?: VerificacionDespeje | null;
}): EstadoVerificacion {
  if (t.estado === "cerrado") return "verificada";
  if (!t.foto_despues_url) return "sin_foto";
  const v = t.verificacion;
  if (!v) return "en_verificacion";
  if (v.despejado && v.confianza >= UMBRAL_CONFIANZA_VERIFICACION) {
    return "verificada";
  }
  return "rechazada";
}

export const TEXTO_VERIFICACION: Record<EstadoVerificacion, string> = {
  sin_foto: "Falta la foto del después",
  en_verificacion: "Foto del después en verificación",
  rechazada: "Foto rechazada: se pidió otra",
  verificada: "Despeje verificado",
};
