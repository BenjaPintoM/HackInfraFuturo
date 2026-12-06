"use client";

import React, { useEffect, useMemo, useRef } from "react";
import { TileLayer, Marker, Tooltip, useMap } from "react-leaflet";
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
  esPantallaTactil,
  htmlPin,
  prefiereMenosMovimiento,
} from "@/lib/mapa";
import { ETIQUETA_RIESGO } from "@/components/ui";

const RING_RIESGO: Record<NivelRiesgo | "pendiente", string> = {
  critico: "color-mix(in srgb, var(--color-riesgo-critico) 28%, transparent)",
  medio: "color-mix(in srgb, var(--color-riesgo-medio) 28%, transparent)",
  bajo: "color-mix(in srgb, var(--color-riesgo-bajo) 28%, transparent)",
  pendiente: "color-mix(in srgb, var(--color-riesgo-pendiente) 28%, transparent)",
};

const ICONOS_CACHE = new Map<string, L.DivIcon>();

function obtenerIconoRiesgo(nivel: NivelRiesgo | null, seleccionado: boolean): L.DivIcon {
  const clave = `${nivel ?? "pendiente"}-${seleccionado ? "sel" : "std"}`;
  const existente = ICONOS_CACHE.get(clave);
  if (existente) return existente;

  const color = nivel ? COLOR_RIESGO[nivel] : "var(--color-riesgo-pendiente)";
  const size = seleccionado ? 20 : 14;
  const icono = L.divIcon({
    className: "custom-pin",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: htmlPin(color, size, seleccionado ? RING_RIESGO[nivel ?? "pendiente"] : null),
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
      map.fitBounds(L.latLngBounds(puntos), { padding: [40, 40], maxZoom: 15, animate: !prefiereMenosMovimiento() });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, version, map]);
  return null;
}

/** Centra el mapa solo cuando el usuario elige un ticket (no al cargar). */
function EnfocarTicket({ objetivo }: { objetivo: { pos: [number, number]; n: number } | null }) {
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
}

export default function MapaComunal({
  tickets,
  ticketActivo,
  onSelectTicket,
  enfoque,
  verTodos,
}: MapaComunalProps) {
  const posiciones = useMemo(() => posicionesSinSuperponer(tickets), [tickets]);
  const puntos = useMemo(() => [...posiciones.values()], [posiciones]);
  const tactil = useMemo(() => esPantallaTactil(), []);

  const objetivo = useMemo(() => {
    if (!enfoque) return null;
    const pos = posiciones.get(enfoque.id);
    return pos ? { pos, n: enfoque.n } : null;
    // Solo cuando cambia el pedido de enfoque, no cuando llegan actualizaciones.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enfoque]);

  const centroInicial: [number, number] = puntos[0] ?? [-33.495, -70.625];

  return (
    <MapaLeaflet
      center={centroInicial}
      zoom={13}
      className="z-0 h-full w-full rounded-xl"
      scrollWheelZoom={false}
      dragging={!tactil}
      touchZoom
      ariaLabel="Mapa de tickets de la comuna"
    >
      <TileLayer
        attribution={MAPA_BASE.attribution}
        url={MAPA_BASE.url}
        maxZoom={MAPA_BASE.maxZoom}
        {...(MAPA_BASE.subdomains ? { subdomains: MAPA_BASE.subdomains } : {})}
      />

      <AjustarATodos puntos={puntos} version={verTodos} />
      <EnfocarTicket objetivo={objetivo} />

      {tickets.map((t) => {
        const seleccionado = ticketActivo?.id === t.id;
        const etiqueta = `Ticket #${t.id} · ${
          t.riesgo ? ETIQUETA_RIESGO[t.riesgo] : "Sin evaluar"
        } · ${ETIQUETA_ESTADO[t.estado]}`;
        return (
          <Marker
            key={t.id}
            position={posiciones.get(t.id) ?? [t.lat, t.lng]}
            title={etiqueta}
            alt={etiqueta}
            icon={obtenerIconoRiesgo(t.riesgo, seleccionado)}
            zIndexOffset={seleccionado ? 1000 : 0}
            eventHandlers={{ click: () => onSelectTicket(t) }}
            keyboard
          >
            <Tooltip direction="top" offset={[0, -10]}>
              #{t.id} · {t.direccion ?? ETIQUETA_ESTADO[t.estado]}
            </Tooltip>
          </Marker>
        );
      })}
    </MapaLeaflet>
  );
}
