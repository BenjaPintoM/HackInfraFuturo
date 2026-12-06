"use client";

import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import {
  LeafletContext,
  createLeafletContext,
  type LeafletContextInterface,
} from "@react-leaflet/core";

/**
 * Reemplazo de `MapContainer` de react-leaflet 5.
 *
 * `MapContainer` llama a `map.remove()` en la limpieza de su efecto pero conserva la
 * misma instancia. Con `cacheComponents`, Next guarda la ruta anterior en `<Activity>`:
 * al volver con "Atrás" los efectos se ejecutan de nuevo y las capas se agregan a un
 * mapa ya destruido ("Cannot read properties of undefined (reading 'appendChild')").
 *
 * Aquí el mapa solo se destruye cuando su nodo sale del DOM (desmontaje real). Si la
 * vista solo se ocultó, se conserva y al volver se recalcula su tamaño.
 */
export function MapaLeaflet({
  center,
  zoom,
  className,
  ariaLabel,
  children,
  ...opciones
}: {
  center: [number, number];
  zoom: number;
  className?: string;
  ariaLabel: string;
  children?: React.ReactNode;
} & L.MapOptions) {
  const nodoRef = useRef<HTMLDivElement>(null);
  const mapaRef = useRef<L.Map | null>(null);
  const [contexto, setContexto] = useState<LeafletContextInterface | null>(null);

  useEffect(() => {
    const nodo = nodoRef.current;
    if (!nodo) return;

    if (!mapaRef.current) {
      const mapa = new L.Map(nodo, opciones);
      mapa.setView(center, zoom);
      mapaRef.current = mapa;
      setContexto(createLeafletContext(mapa));
    } else {
      // Volvió a mostrarse: mientras estuvo oculto (display: none) su tamaño era 0.
      mapaRef.current.invalidateSize();
    }

    return () => {
      const mapa = mapaRef.current;
      setTimeout(() => {
        if (mapa && !nodo.isConnected) {
          mapa.remove();
          if (mapaRef.current === mapa) mapaRef.current = null;
        }
      }, 0);
    };
    // Las opciones iniciales solo se usan al crear el mapa, como en MapContainer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div ref={nodoRef} className={className} aria-label={ariaLabel}>
      {contexto && (
        <LeafletContext value={contexto}>{children}</LeafletContext>
      )}
    </div>
  );
}
