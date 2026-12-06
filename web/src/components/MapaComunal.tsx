"use client";

import React, { useEffect, useMemo, useRef } from "react";
import {
  TileLayer,
  Marker,
  Tooltip,
  Circle,
  Polyline,
  useMap,
} from "react-leaflet";
import L from "leaflet";
import { MapaLeaflet } from "@/components/MapaLeaflet";
import {
  COLOR_RIESGO,
  ETIQUETA_ESTADO,
  type Ticket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";
import {
  MAPA_BASE,
  MAPA_OSCURO,
  esPantallaTactil,
  htmlPin,
  prefiereMenosMovimiento,
} from "@/lib/mapa";
import {
  formatearDecimalCl,
  type EvaluacionTemporal,
} from "@/lib/simulador";
import type { RutaPreventiva } from "@/lib/ruta";
import { ETIQUETA_RIESGO } from "@/components/ui";

const RING_RIESGO: Record<NivelRiesgo | "pendiente", string> = {
  critico: "color-mix(in srgb, var(--color-riesgo-critico) 32%, transparent)",
  medio: "color-mix(in srgb, var(--color-riesgo-medio) 32%, transparent)",
  bajo: "color-mix(in srgb, var(--color-riesgo-bajo) 32%, transparent)",
  pendiente: "color-mix(in srgb, var(--color-riesgo-pendiente) 32%, transparent)",
};

const ICONOS_CACHE = new Map<string, L.DivIcon>();

function obtenerIconoRiesgo(
  nivel: NivelRiesgo | null,
  seleccionado: boolean,
  opciones?: { pulso?: boolean; protegido?: boolean; ordenRuta?: number }
): L.DivIcon {
  const pulso = Boolean(opciones?.pulso);
  const protegido = Boolean(opciones?.protegido);
  const ordenRuta = opciones?.ordenRuta ?? 0;
  const clave = `${nivel ?? "pendiente"}-${seleccionado ? "sel" : "std"}-${pulso ? "p" : "n"}-${protegido ? "ok" : "no"}-r${ordenRuta}`;
  const existente = ICONOS_CACHE.get(clave);
  if (existente) return existente;

  if (ordenRuta > 0) {
    const color = nivel ? COLOR_RIESGO[nivel] : "#0057ff";
    const size = seleccionado ? 30 : 26;
    const clasePulso = pulso ? "guardared-pin-pulse" : "";
    const sombra = seleccionado
      ? `box-shadow: 0 0 0 2px #ffffff, 0 0 0 6px ${RING_RIESGO[nivel ?? "pendiente"]};`
      : "box-shadow: 0 0 0 2px #ffffff, 0 3px 10px rgba(0,0,0,0.45);";
    const icono = L.divIcon({
      className: "custom-pin",
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
      html: `<div class="${clasePulso}" style="width:${size}px;height:${size}px;border-radius:9999px;background-color:${color};color:#ffffff;font-weight:800;font-size:${seleccionado ? 13 : 12}px;line-height:1;display:flex;align-items:center;justify-content:center;font-family:ui-sans-serif,system-ui,sans-serif;${sombra}">${ordenRuta}</div>`,
    });
    ICONOS_CACHE.set(clave, icono);
    return icono;
  }

  if (protegido) {
    const size = seleccionado ? 26 : 22;
    const anillo = seleccionado
      ? "box-shadow: 0 0 0 1px rgba(15,23,42,0.55), 0 0 0 6px rgba(16,185,129,0.35);"
      : "box-shadow: 0 0 0 1px rgba(15,23,42,0.55), 0 2px 10px rgba(16,185,129,0.55);";
    const icono = L.divIcon({
      className: "custom-pin",
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
      html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background-color:#059669;border:2.5px solid #ffffff;display:flex;align-items:center;justify-content:center;${anillo}"><svg width="${size - 9}" height="${size - 9}" viewBox="0 0 16 16" fill="none" stroke="#ffffff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 8.5L6.5 11.5L12.5 4.5"/></svg></div>`,
    });
    ICONOS_CACHE.set(clave, icono);
    return icono;
  }

  const color = nivel ? COLOR_RIESGO[nivel] : "var(--color-riesgo-pendiente)";
  const size = seleccionado ? 20 : pulso ? 18 : 14;
  const htmlBase = pulso
    ? `<div class="guardared-pin-pulse" style="width:${size}px;height:${size}px;border-radius:9999px;background-color:${color};border:2.5px solid #ffffff;"></div>`
    : htmlPin(color, size, seleccionado ? RING_RIESGO[nivel ?? "pendiente"] : null);

  const icono = L.divIcon({
    className: "custom-pin",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: htmlBase,
  });
  ICONOS_CACHE.set(clave, icono);
  return icono;
}

/**
 * Tickets con la misma ubicación (o a pocos metros) se dibujarían uno encima del otro
 * y solo el de arriba se podría seleccionar. Se reparten en un círculo pequeño
 * (~25 m) alrededor de su posición para que todos se vean y se puedan tocar.
 */
function posicionesSinSuperponer(tickets: Ticket[]): Map<number, [number, number]> {
  const grupos = new Map<string, Ticket[]>();
  for (const t of tickets) {
    const clave = `${t.lat.toFixed(4)},${t.lng.toFixed(4)}`;
    grupos.set(clave, [...(grupos.get(clave) ?? []), t]);
  }
  const posiciones = new Map<number, [number, number]>();
  const RADIO = 0.00022;
  for (const grupo of grupos.values()) {
    if (grupo.length === 1) {
      posiciones.set(grupo[0].id, [grupo[0].lat, grupo[0].lng]);
      continue;
    }
    const lat0 = grupo.reduce((a, t) => a + t.lat, 0) / grupo.length;
    const lng0 = grupo.reduce((a, t) => a + t.lng, 0) / grupo.length;
    const ordenados = [...grupo].sort((a, b) => a.id - b.id);
    ordenados.forEach((t, i) => {
      const ang = (2 * Math.PI * i) / ordenados.length - Math.PI / 2;
      const factorLng = 1 / Math.cos((lat0 * Math.PI) / 180);
      posiciones.set(t.id, [
        lat0 + RADIO * Math.sin(ang),
        lng0 + RADIO * Math.cos(ang) * factorLng,
      ]);
    });
  }
  return posiciones;
}

/** Encuadra todos los tickets al cargar y cuando se pide "Ver todos". */
function AjustarATodos({
  puntos,
  version,
}: {
  puntos: [number, number][];
  version: number;
}) {
  const map = useMap();
  const yaAjustado = useRef(false);
  const clave = puntos.map((p) => p.join(",")).join("|");

  useEffect(() => {
    if (puntos.length === 0) return;
    if (yaAjustado.current && version === 0) return;
    yaAjustado.current = true;
    if (puntos.length === 1) {
      map.setView(puntos[0], 15, { animate: false });
    } else {
      map.fitBounds(L.latLngBounds(puntos), {
        padding: [40, 40],
        maxZoom: 15,
        animate: !prefiereMenosMovimiento(),
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, version, map]);
  return null;
}

/** Invalida el tamaño del lienzo Leaflet al entrar/salir de Sala de Crisis. */
function RedimensionarMapa({
  expandido,
  puntos,
}: {
  expandido: boolean;
  puntos: [number, number][];
}) {
  const map = useMap();
  const inicial = useRef(true);

  useEffect(() => {
    if (inicial.current) {
      inicial.current = false;
      return;
    }
    const id = window.setTimeout(() => {
      map.invalidateSize();
      if (puntos.length > 1) {
        map.fitBounds(L.latLngBounds(puntos), {
          padding: [48, 48],
          maxZoom: 15,
          animate: !prefiereMenosMovimiento(),
        });
      }
    }, 80);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [expandido, map]);

  return null;
}

/** Centra el mapa solo cuando el usuario elige un ticket (no al cargar). */
function EnfocarTicket({
  objetivo,
}: {
  objetivo: { pos: [number, number]; n: number } | null;
}) {
  const map = useMap();
  useEffect(() => {
    if (!objetivo) return;
    if (prefiereMenosMovimiento()) {
      map.setView(objetivo.pos, Math.max(map.getZoom(), 15), { animate: false });
    } else {
      map.flyTo(objetivo.pos, Math.max(map.getZoom(), 15), { duration: 0.6 });
    }
  }, [objetivo, map]);
  return null;
}

interface MapaComunalProps {
  tickets: Ticket[];
  ticketActivo: Ticket | null;
  onSelectTicket: (ticket: Ticket) => void;
  /** Cambia cada vez que el usuario elige un ticket fuera del mapa (lista, aviso). */
  enfoque: { id: number; n: number } | null;
  /** Se incrementa para volver a encuadrar todos los tickets. */
  verTodos: number;
  /** Cuando está activo el Simulador de Temporal, activa modo radar oscuro y zonas de impacto. */
  simulacionActiva?: boolean;
  evaluaciones?: Map<number, EvaluacionTemporal>;
  /** Cuando está activa la Ruta Preventiva, dibuja la polilínea numerada 1 -> 2 -> 3. */
  rutaActiva?: boolean;
  ruta?: RutaPreventiva | null;
  /** True cuando el mapa está expandido en modo Sala de Crisis. */
  expandido?: boolean;
}

export default function MapaComunal({
  tickets,
  ticketActivo,
  onSelectTicket,
  enfoque,
  verTodos,
  simulacionActiva = false,
  evaluaciones,
  rutaActiva = false,
  ruta = null,
  expandido = false,
}: MapaComunalProps) {
  const posiciones = useMemo(() => posicionesSinSuperponer(tickets), [tickets]);
  const puntos = useMemo(() => [...posiciones.values()], [posiciones]);
  const tactil = useMemo(() => esPantallaTactil(), []);

  const ordenPorTicket = useMemo(() => {
    const mapa = new Map<number, number>();
    if (!rutaActiva || !ruta) return mapa;
    for (const p of ruta.paradas) {
      mapa.set(p.ticket.id, p.orden);
    }
    return mapa;
  }, [rutaActiva, ruta]);

  const puntosRuta = useMemo<[number, number][]>(() => {
    if (!rutaActiva || !ruta || ruta.paradas.length < 2) return [];
    return ruta.paradas.map(
      (p) => posiciones.get(p.ticket.id) ?? [p.ticket.lat, p.ticket.lng]
    );
  }, [rutaActiva, ruta, posiciones]);

  const objetivo = useMemo(() => {
    if (!enfoque) return null;
    const pos = posiciones.get(enfoque.id);
    return pos ? { pos, n: enfoque.n } : null;
    // Solo cuando cambia el pedido de enfoque, no cuando llegan actualizaciones.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enfoque]);

  const centroInicial: [number, number] = puntos[0] ?? [-33.495, -70.625];
  const capaBase = simulacionActiva ? MAPA_OSCURO : MAPA_BASE;
  const colorLineaRuta = simulacionActiva ? "#38bdf8" : "#0057ff";

  return (
    <MapaLeaflet
      center={centroInicial}
      zoom={13}
      className="z-0 h-full w-full rounded-xl"
      scrollWheelZoom={expandido}
      dragging={!tactil}
      touchZoom
      ariaLabel="Mapa de tickets de la comuna"
    >
      <TileLayer
        key={simulacionActiva ? "radar-oscuro" : "mapa-diurno"}
        attribution={capaBase.attribution}
        url={capaBase.url}
        maxZoom={capaBase.maxZoom}
        {...(capaBase.subdomains ? { subdomains: capaBase.subdomains } : {})}
      />

      <AjustarATodos puntos={puntos} version={verTodos} />
      <RedimensionarMapa expandido={expandido} puntos={puntos} />
      <EnfocarTicket objetivo={objetivo} />

      {simulacionActiva &&
        tickets.map((t) => {
          const ev = evaluaciones?.get(t.id);
          if (!ev) return null;
          const pos = posiciones.get(t.id) ?? [t.lat, t.lng];
          if (ev.criticoActivo) {
            return (
              <Circle
                key={`zona-crit-${t.id}`}
                center={pos}
                radius={ev.nuevoCritico ? 330 : 260}
                interactive={false}
                pathOptions={{
                  color: "#ef4444",
                  fillColor: "#ef4444",
                  fillOpacity: ev.nuevoCritico ? 0.24 : 0.16,
                  weight: ev.nuevoCritico ? 2.2 : 1.4,
                  dashArray: ev.nuevoCritico ? "6 6" : undefined,
                }}
              />
            );
          }
          if (ev.protegidoPorPoda) {
            return (
              <Circle
                key={`zona-ok-${t.id}`}
                center={pos}
                radius={220}
                interactive={false}
                pathOptions={{
                  color: "#10b981",
                  fillColor: "#10b981",
                  fillOpacity: 0.2,
                  weight: 1.8,
                }}
              />
            );
          }
          return null;
        })}

      {puntosRuta.length >= 2 && (
        <>
          {/* Halo de contraste detrás de la ruta */}
          <Polyline
            positions={puntosRuta}
            interactive={false}
            pathOptions={{
              color: colorLineaRuta,
              weight: 10,
              opacity: simulacionActiva ? 0.28 : 0.18,
              lineCap: "round",
              lineJoin: "round",
            }}
          />
          {/* Trazado principal animado */}
          <Polyline
            positions={puntosRuta}
            interactive={false}
            pathOptions={{
              color: colorLineaRuta,
              weight: 4,
              opacity: 0.95,
              dashArray: "10 8",
              lineCap: "round",
              lineJoin: "round",
              className: "guardared-route-flow",
            }}
          />
        </>
      )}

      {tickets.map((t) => {
        const seleccionado = ticketActivo?.id === t.id;
        const ev = simulacionActiva ? evaluaciones?.get(t.id) : undefined;
        const nivelMostrado: NivelRiesgo | null =
          simulacionActiva && ev ? ev.nivelSimulado : t.riesgo;
        const protegido = Boolean(simulacionActiva && ev?.protegidoPorPoda);
        const pulso = Boolean(simulacionActiva && ev?.criticoActivo);
        const ordenRuta = ordenPorTicket.get(t.id) ?? 0;

        const prefijoRuta = ordenRuta > 0 ? `Parada ${ordenRuta} · ` : "";
        const sufijoSimulacion = protegido
          ? " · Protegido por poda previa"
          : simulacionActiva && ev?.nuevoCritico && ev.indiceSimulado !== null
            ? ` · Sube a Crítico (${formatearDecimalCl(ev.indiceSimulado)})`
            : simulacionActiva && ev?.escalo && nivelMostrado
              ? ` · Sube a ${ETIQUETA_RIESGO[nivelMostrado]}`
              : "";

        const etiqueta = `${prefijoRuta}Ticket #${t.id} · ${
          protegido
            ? "Protegido"
            : nivelMostrado
              ? ETIQUETA_RIESGO[nivelMostrado]
              : "Sin evaluar"
        } · ${ETIQUETA_ESTADO[t.estado]}`;

        return (
          <Marker
            // Leaflet no actualiza title/alt después de crear el marcador: se recrea al cambiar.
            key={`${t.id}-${etiqueta}`}
            position={posiciones.get(t.id) ?? [t.lat, t.lng]}
            title={etiqueta}
            alt={etiqueta}
            icon={obtenerIconoRiesgo(nivelMostrado, seleccionado, {
              pulso,
              protegido,
              ordenRuta,
            })}
            zIndexOffset={
              seleccionado
                ? 1000
                : ordenRuta > 0
                  ? 800 - ordenRuta * 10
                  : pulso
                    ? 600
                    : protegido
                      ? 400
                      : 0
            }
            eventHandlers={{ click: () => onSelectTicket(t) }}
            keyboard
          >
            <Tooltip direction="top" offset={[0, -12]}>
              {prefijoRuta}#{t.id} · {t.direccion ?? ETIQUETA_ESTADO[t.estado]}
              {sufijoSimulacion}
            </Tooltip>
          </Marker>
        );
      })}
    </MapaLeaflet>
  );
}
