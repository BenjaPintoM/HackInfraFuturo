"use client";

import React, { useMemo } from "react";
import { TileLayer, Marker } from "react-leaflet";
import L from "leaflet";
import { MapaLeaflet } from "@/components/MapaLeaflet";
import { COLOR_RIESGO, type NivelRiesgo } from "@/contracts/typescript/contrato";
import { MAPA_BASE, esPantallaTactil, htmlPin } from "@/lib/mapa";

/** Mapa pequeño de solo lectura con la ubicación de un ticket (seguimiento público). */
export default function MapaUbicacion({
  lat,
  lng,
  riesgo,
  descripcion,
}: {
  lat: number;
  lng: number;
  riesgo: NivelRiesgo | null;
  descripcion: string;
}) {
  const icono = useMemo(
    () =>
      L.divIcon({
        className: "custom-pin",
        iconSize: [18, 18],
        iconAnchor: [9, 9],
        html: htmlPin(riesgo ? COLOR_RIESGO[riesgo] : "var(--color-riesgo-pendiente)", 18, null),
      }),
    [riesgo]
  );
  const tactil = useMemo(() => esPantallaTactil(), []);

  return (
    <MapaLeaflet
      center={[lat, lng]}
      zoom={16}
      className="z-0 h-full w-full"
      scrollWheelZoom={false}
      dragging={!tactil}
      ariaLabel={`Mapa: ${descripcion}`}
    >
      <TileLayer
        attribution={MAPA_BASE.attribution}
        url={MAPA_BASE.url}
        maxZoom={MAPA_BASE.maxZoom}
        {...(MAPA_BASE.subdomains ? { subdomains: MAPA_BASE.subdomains } : {})}
      />
      <Marker position={[lat, lng]} icon={icono} title={descripcion} alt={descripcion} />
    </MapaLeaflet>
  );
}
