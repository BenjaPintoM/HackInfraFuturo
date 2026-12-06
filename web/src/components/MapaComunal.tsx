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

function crearIconoRiesgo(nivel: NivelRiesgo | null, seleccionado: boolean) {
  const color = nivel ? COLOR_RIESGO[nivel] : "#64748b";
  const size = seleccionado ? 20 : 14;
  const ring = seleccionado
    ? "box-shadow: 0 0 0 6px rgba(220, 38, 38, 0.25);"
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

function CentrarMapa({ coords }: { coords: [number, number] | null }) {
  const map = useMap();
  useEffect(() => {
    if (coords) {
      map.flyTo(coords, 15, { duration: 0.7 });
    }
  }, [coords, map]);
  return null;
}

interface MapaComunalProps {
  tickets: Ticket[];
  ticketActivo: Ticket | null;
  onSelectTicket: (ticket: Ticket) => void;
  onAprobarDespacho: (ticketId: number) => Promise<void>;
  aprobandoId: number | null;
}

export default function MapaComunal({
  tickets,
  ticketActivo,
  onSelectTicket,
  onAprobarDespacho,
  aprobandoId,
}: MapaComunalProps) {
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
        <CentrarMapa coords={[ticketActivo.lat, ticketActivo.lng]} />
      )}

      {tickets.map((t) => {
        const esCritico = t.riesgo === "critico";
        const puedeAprobar = puedeTransicionar(t.estado, "aprobado");
        const etiquetaBadge = t.analisis
          ? `${ETIQUETA_CONTACTO[t.analisis.contacto] || "Contacto"} · ${
              ETIQUETA_LINEA[t.analisis.tipo_linea] || "Media tensión"
            }`
          : "Contacto · Media tensión";

        return (
          <Marker
            key={t.id}
            position={[t.lat, t.lng]}
            icon={crearIconoRiesgo(t.riesgo, ticketActivo?.id === t.id)}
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
                    {esCritico && (
                      <span className="absolute top-2 left-2 rounded-md bg-riesgo-critico px-2 py-0.5 text-[10px] font-bold text-white">
                        {etiquetaBadge}
                      </span>
                    )}
                  </div>
                )}

                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Ticket #{t.id} · Riesgo{" "}
                    {(t.riesgo || "pendiente").toUpperCase()}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {t.direccion || `${t.lat.toFixed(4)}, ${t.lng.toFixed(4)}`}
                  </p>
                </div>

                <div className="space-y-1 text-[11px] leading-snug">
                  {t.analisis?.confianza != null && (
                    <p className="font-semibold text-amber-600">
                      Confianza de la IA {Math.round(t.analisis.confianza * 100)}%
                    </p>
                  )}
                  <p className="font-semibold text-riesgo-critico">
                    Viento pronosticado:{" "}
                    {t.clima?.rafaga_max_kmh
                      ? `${Math.round(t.clima.rafaga_max_kmh)} km/h`
                      : "60 km/h el jueves"}
                  </p>
                  <p className="text-slate-600">
                    Jurisdicción:{" "}
                    {t.jurisdiccion === "municipal"
                      ? "Cuadrilla municipal"
                      : "Contratista eléctrica"}
                  </p>
                  <p className="text-slate-400">Asignada a PodaSur SpA</p>
                </div>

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
