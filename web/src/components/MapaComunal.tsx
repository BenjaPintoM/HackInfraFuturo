"use client";

import React, { useEffect } from "react";
import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
import L from "leaflet";
import {
  COLOR_RIESGO,
  ETIQUETA_ESTADO,
  puedeTransicionar,
  type Ticket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";

const ETIQUETA_CONTACTO: Record<string, string> = {
  contacto: "Contacto",
  cerca: "Cerca (<1 m)",
  despejado: "Despejado",
};

const ETIQUETA_LINEA: Record<string, string> = {
  media_tension: "Media tensión",
  baja_tension: "Baja tensión",
  telecomunicaciones: "Telecomunicaciones",
  desconocida: "Red eléctrica",
};

const RING_RIESGO: Record<NivelRiesgo, string> = {
  critico: "rgba(220, 38, 38, 0.28)",
  medio: "rgba(245, 158, 11, 0.28)",
  bajo: "rgba(22, 163, 74, 0.28)",
};

function crearIconoRiesgo(nivel: NivelRiesgo | null, seleccionado: boolean) {
  const color = nivel ? COLOR_RIESGO[nivel] : "var(--color-riesgo-pendiente, #64748b)";
  const ringColor = nivel ? RING_RIESGO[nivel] : "rgba(100, 116, 139, 0.28)";
  const size = seleccionado ? 20 : 14;
  const ring = seleccionado
    ? `box-shadow: 0 0 0 6px ${ringColor};`
    : "box-shadow: 0 2px 5px rgba(0,0,0,0.3);";

  return L.divIcon({
    className: "custom-pin",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="
      width: ${size}px;
      height: ${size}px;
      border-radius: 9999px;
      background-color: ${color};
      border: 2.5px solid #ffffff;
      ${ring}
    "></div>`,
  });
}

function CentrarMapa({
  ticketId,
  lat,
  lng,
}: {
  ticketId: number;
  lat: number;
  lng: number;
}) {
  const map = useMap();
  useEffect(() => {
    map.flyTo([lat, lng], 15, { duration: 0.7 });
  }, [ticketId, lat, lng, map]);
  return null;
}

interface MapaComunalProps {
  tickets: Ticket[];
  ticketActivo: Ticket | null;
  onSelectTicket: (ticket: Ticket) => void;
  onAprobarDespacho: (ticketId: number) => Promise<void>;
  aprobandoId: number | null;
  errorAprobar: string | null;
}

export default function MapaComunal({
  tickets,
  ticketActivo,
  onSelectTicket,
  onAprobarDespacho,
  aprobandoId,
  errorAprobar,
}: MapaComunalProps) {
  // Centro por defecto en San Joaquín, Santiago
  const centroInicial: [number, number] =
    tickets.length > 0 ? [tickets[0].lat, tickets[0].lng] : [-33.495, -70.625];

  return (
    <MapContainer
      center={centroInicial}
      zoom={14}
      className="h-full w-full rounded-xl z-0"
      scrollWheelZoom={true}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
      />

      {ticketActivo && (
        <CentrarMapa
          ticketId={ticketActivo.id}
          lat={ticketActivo.lat}
          lng={ticketActivo.lng}
        />
      )}

      {tickets.map((t) => {
        const seleccionado = ticketActivo?.id === t.id;
        const puedeAprobar = puedeTransicionar(t.estado, "aprobado");
        const etiquetaBadge = t.analisis
          ? `${ETIQUETA_CONTACTO[t.analisis.contacto] ?? t.analisis.contacto} · ${
              ETIQUETA_LINEA[t.analisis.tipo_linea] ?? t.analisis.tipo_linea
            }`
          : null;

        return (
          <Marker
            key={t.id}
            position={[t.lat, t.lng]}
            title={`Ticket #${t.id} - ${
              t.riesgo ? `Riesgo ${t.riesgo}` : ETIQUETA_ESTADO[t.estado]
            }`}
            icon={crearIconoRiesgo(t.riesgo, seleccionado)}
            eventHandlers={{
              click: () => onSelectTicket(t),
            }}
          >
            <Popup className="min-w-[270px]">
              <div className="space-y-2.5 font-sans">
                {t.foto_antes_url && (
                  <div className="relative h-28 w-full overflow-hidden rounded-lg bg-slate-100">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={t.foto_antes_url}
                      alt={`Ticket #${t.id}`}
                      className="h-full w-full object-cover"
                    />
                    {etiquetaBadge && (
                      <span
                        style={{
                          backgroundColor: t.riesgo
                            ? COLOR_RIESGO[t.riesgo]
                            : "#475569",
                        }}
                        className="absolute top-2 left-2 rounded-md px-2 py-0.5 text-[10px] font-bold text-white"
                      >
                        {etiquetaBadge}
                      </span>
                    )}
                  </div>
                )}

                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Ticket #{t.id} ·{" "}
                    {t.riesgo
                      ? `Riesgo ${t.riesgo.toUpperCase()}`
                      : ETIQUETA_ESTADO[t.estado]}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {t.direccion ?? `${t.lat.toFixed(4)}, ${t.lng.toFixed(4)}`}
                  </p>
                </div>

                <div className="space-y-1 text-[11px] leading-snug">
                  <p className="text-slate-600">
                    Confianza IA:{" "}
                    <span className="font-semibold text-slate-800">
                      {t.analisis?.confianza != null
                        ? `${Math.round(t.analisis.confianza * 100)}%`
                        : "Pendiente de análisis"}
                    </span>
                  </p>
                  <p className="text-slate-600">
                    Ráfaga máxima (72 h):{" "}
                    <span className="font-semibold text-slate-800">
                      {t.clima?.rafaga_max_kmh != null
                        ? `${Math.round(t.clima.rafaga_max_kmh)} km/h`
                        : "—"}
                    </span>
                  </p>
                  <p className="text-slate-600">
                    Jurisdicción:{" "}
                    <span className="font-semibold text-slate-800">
                      {t.jurisdiccion === "municipal"
                        ? "Cuadrilla municipal"
                        : t.jurisdiccion === "electrica"
                        ? "Contratista eléctrica"
                        : "Por determinar"}
                    </span>
                  </p>
                  {t.analisis?.descripcion && (
                    <p className="rounded-md bg-slate-50 p-1.5 text-slate-600">
                      {t.analisis.descripcion}
                    </p>
                  )}
                </div>

                {errorAprobar && seleccionado && (
                  <p
                    role="alert"
                    className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] font-medium text-riesgo-critico"
                  >
                    {errorAprobar}
                  </p>
                )}

                {puedeAprobar ? (
                  <button
                    type="button"
                    disabled={aprobandoId === t.id}
                    onClick={() => onAprobarDespacho(t.id)}
                    className="w-full rounded-lg bg-brand py-2.5 text-xs font-semibold text-white transition hover:bg-brand-hover disabled:opacity-50"
                  >
                    {aprobandoId === t.id
                      ? "Aprobando..."
                      : "Aprobar despacho"}
                  </button>
                ) : (
                  <div className="rounded-lg bg-emerald-50 py-2 text-center text-xs font-semibold text-emerald-700">
                    {ETIQUETA_ESTADO[t.estado]}
                  </div>
                )}
              </div>
            </Popup>
          </Marker>
        );
      })}
    </MapContainer>
  );
}
