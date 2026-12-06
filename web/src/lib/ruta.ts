/**
 * Planificador de Ruta Preventiva Óptima para cuadrillas.
 *
 * Ordena los tickets abiertos ponderando índice de riesgo y cercanía geográfica
 * (Haversine) y construye un enlace nativo multi-parada de Google Maps.
 * 100 % en el cliente, sin APIs externas ni claves adicionales.
 */

import type { NivelRiesgo, Ticket } from "@/contracts/typescript/contrato";
import type { EvaluacionTemporal } from "@/lib/simulador";

export interface ParadaRuta {
  orden: number;
  ticket: Ticket;
  nivelEfectivo: NivelRiesgo | null;
  indicePrioridad: number;
  /** Distancia vial estimada desde la parada anterior (0 para la primera). */
  distanciaTramoKm: number;
}

export interface RutaPreventiva {
  paradas: ParadaRuta[];
  distanciaTotalKm: number;
  distanciaOrdenLlegadaKm: number;
  ahorroKm: number;
  tiempoTrasladoMin: number;
  tiempoTotalEstimadoMin: number;
  riesgoCubiertoPct: number;
  urlGoogleMaps: string | null;
}

/** Factor empírico de red vial urbana sobre distancia geodésica en línea recta. */
const FACTOR_VIAL_URBANO = 1.28;
/** Velocidad urbana promedio de camión/cuadrilla de poda (km/h). */
const VELOCIDAD_URBANA_KMH = 26;
/** Tiempo promedio estimado de intervención en terreno por punto (minutos). */
const MINUTOS_PODA_POR_PUNTO = 18;

export function distanciaGeodesicaKm(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  const R = 6371;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

function prioridadTicket(
  ticket: Ticket,
  evaluaciones: Map<number, EvaluacionTemporal> | undefined,
  simulacionActiva: boolean
): { indice: number; nivel: NivelRiesgo | null } {
  const ev = evaluaciones?.get(ticket.id);
  const nivel = simulacionActiva && ev ? ev.nivelSimulado : ticket.riesgo;
  const indiceCrudo =
    simulacionActiva && ev?.indiceSimulado != null
      ? ev.indiceSimulado
      : ticket.riesgo_detalle?.indice ??
        (nivel === "critico" ? 1.2 : nivel === "medio" ? 0.65 : 0.25);
  return { indice: Math.max(0.1, indiceCrudo), nivel };
}

function distanciaSecuenciaVial(secuencia: Ticket[]): number {
  let total = 0;
  for (let i = 1; i < secuencia.length; i += 1) {
    total +=
      distanciaGeodesicaKm(
        secuencia[i - 1].lat,
        secuencia[i - 1].lng,
        secuencia[i].lat,
        secuencia[i].lng
      ) * FACTOR_VIAL_URBANO;
  }
  return Math.round(total * 10) / 10;
}

function construirUrlGoogleMaps(paradas: Ticket[]): string | null {
  if (paradas.length === 0) return null;
  const coord = (t: Ticket) => `${t.lat.toFixed(6)},${t.lng.toFixed(6)}`;
  if (paradas.length === 1) {
    return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(
      coord(paradas[0])
    )}&travelmode=driving`;
  }
  const origen = coord(paradas[0]);
  const destino = coord(paradas[paradas.length - 1]);
  const intermedios = paradas.slice(1, -1).map(coord);
  const params = new URLSearchParams({
    api: "1",
    origin: origen,
    destination: destino,
    travelmode: "driving",
  });
  if (intermedios.length > 0) {
    params.set("waypoints", intermedios.join("|"));
  }
  return `https://www.google.com/maps/dir/?${params.toString()}`;
}

/**
 * Calcula una ruta preventiva sobre los tickets abiertos con intervención pendiente.
 * Parte siempre por el punto de mayor riesgo y encadena los siguientes balanceando
 * urgencia (índice de riesgo) y proximidad para minimizar traslados de cuadrilla.
 */
export function calcularRutaPreventiva(
  tickets: Ticket[],
  evaluaciones?: Map<number, EvaluacionTemporal>,
  simulacionActiva = false
): RutaPreventiva {
  const abiertos = tickets.filter(
    (t) =>
      t.estado === "analizado" ||
      t.estado === "aprobado" ||
      t.estado === "despachado"
  );

  if (abiertos.length === 0) {
    return {
      paradas: [],
      distanciaTotalKm: 0,
      distanciaOrdenLlegadaKm: 0,
      ahorroKm: 0,
      tiempoTrasladoMin: 0,
      tiempoTotalEstimadoMin: 0,
      riesgoCubiertoPct: 0,
      urlGoogleMaps: null,
    };
  }

  const infoPorId = new Map(
    abiertos.map((t) => [
      t.id,
      prioridadTicket(t, evaluaciones, simulacionActiva),
    ])
  );

  // Orden cronológico de llegada para comparar ahorro de kilómetros
  const ordenLlegada = [...abiertos].sort(
    (a, b) =>
      new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
  );
  const distanciaOrdenLlegadaKm = distanciaSecuenciaVial(ordenLlegada);

  // 1. Primera parada: mayor índice de riesgo (desempate por fecha más antigua)
  const restantes = [...abiertos].sort((a, b) => {
    const pa = infoPorId.get(a.id)!.indice;
    const pb = infoPorId.get(b.id)!.indice;
    if (pb !== pa) return pb - pa;
    return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
  });

  const ordenados: Ticket[] = [restantes.shift()!];
  const tramos: number[] = [0];

  // 2. Siguientes paradas: vecino cercano ponderado por urgencia
  while (restantes.length > 0) {
    const actual = ordenados[ordenados.length - 1];
    let mejorIdx = 0;
    let mejorCosto = Number.POSITIVE_INFINITY;

    for (let i = 0; i < restantes.length; i += 1) {
      const cand = restantes[i];
      const distKm =
        distanciaGeodesicaKm(actual.lat, actual.lng, cand.lat, cand.lng) *
        FACTOR_VIAL_URBANO;
      const prioridad = infoPorId.get(cand.id)!.indice;
      // Prioridad alta reduce fuertemente el costo efectivo para atender críticos primero
      const costo = (distKm + 0.35) / Math.pow(prioridad + 0.4, 1.35);
      if (costo < mejorCosto) {
        mejorCosto = costo;
        mejorIdx = i;
      }
    }

    const siguiente = restantes.splice(mejorIdx, 1)[0];
    const distTramo =
      Math.round(
        distanciaGeodesicaKm(
          actual.lat,
          actual.lng,
          siguiente.lat,
          siguiente.lng
        ) *
          FACTOR_VIAL_URBANO *
          10
      ) / 10;
    ordenados.push(siguiente);
    tramos.push(distTramo);
  }

  const distanciaTotalKm =
    Math.round(tramos.reduce((acc, d) => acc + d, 0) * 10) / 10;
  const ahorroKm = Math.max(
    0,
    Math.round((distanciaOrdenLlegadaKm - distanciaTotalKm) * 10) / 10
  );
  const tiempoTrasladoMin = Math.max(
    ordenados.length > 1 ? 4 : 0,
    Math.round((distanciaTotalKm / VELOCIDAD_URBANA_KMH) * 60)
  );
  const tiempoTotalEstimadoMin =
    tiempoTrasladoMin + ordenados.length * MINUTOS_PODA_POR_PUNTO;

  const sumaRiesgoTotal = abiertos.reduce(
    (acc, t) => acc + infoPorId.get(t.id)!.indice,
    0
  );
  const sumaRiesgoRuta = ordenados.reduce(
    (acc, t) => acc + infoPorId.get(t.id)!.indice,
    0
  );
  const riesgoCubiertoPct =
    sumaRiesgoTotal > 0
      ? Math.round((sumaRiesgoRuta / sumaRiesgoTotal) * 100)
      : 0;

  const paradas: ParadaRuta[] = ordenados.map((ticket, i) => {
    const info = infoPorId.get(ticket.id)!;
    return {
      orden: i + 1,
      ticket,
      nivelEfectivo: info.nivel,
      indicePrioridad: info.indice,
      distanciaTramoKm: tramos[i],
    };
  });

  return {
    paradas,
    distanciaTotalKm,
    distanciaOrdenLlegadaKm,
    ahorroKm,
    tiempoTrasladoMin,
    tiempoTotalEstimadoMin,
    riesgoCubiertoPct,
    urlGoogleMaps: construirUrlGoogleMaps(ordenados),
  };
}
