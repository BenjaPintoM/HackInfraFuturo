const CARTO_API_KEY = (process.env.NEXT_PUBLIC_CARTO_KEY ?? "").trim();

/** Capa base compartida por los mapas (CARTO Voyager con clave; si no, OSM). */
export const MAPA_BASE = CARTO_API_KEY
  ? {
      url: `https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(
        CARTO_API_KEY
      )}`,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, &copy; <a href="https://carto.com/attributions">CARTO</a>',
      subdomains: "abcd" as string | undefined,
      maxZoom: 20,
    }
  : {
      url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      subdomains: undefined as string | undefined,
      maxZoom: 19,
    };

/** Capa oscura estilo radar para el Simulador de Temporal / Sala de Crisis. */
export const MAPA_OSCURO = CARTO_API_KEY
  ? {
      url: `https://{s}.basemaps.cartocdn.com/rastertiles/dark_all/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(
        CARTO_API_KEY
      )}`,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, &copy; <a href="https://carto.com/attributions">CARTO</a>',
      subdomains: "abcd" as string | undefined,
      maxZoom: 20,
    }
  : {
      url: "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, &copy; <a href="https://carto.com/attributions">CARTO</a>',
      subdomains: "abcd" as string | undefined,
      maxZoom: 20,
    };

export function prefiereMenosMovimiento(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

/** Pantallas táctiles: el mapa no debe capturar el arrastre con un dedo. */
export function esPantallaTactil(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(pointer: coarse)").matches === true
  );
}

/** HTML del pin circular por color; borde blanco + anillo oscuro para contraste sobre cualquier fondo. */
export function htmlPin(color: string, size: number, anillo: string | null): string {
  const sombra = anillo
    ? `box-shadow: 0 0 0 1px rgba(15,23,42,0.55), 0 0 0 6px ${anillo};`
    : "box-shadow: 0 0 0 1px rgba(15,23,42,0.55), 0 2px 5px rgba(0,0,0,0.3);";
  return `<div style="width:${size}px;height:${size}px;border-radius:9999px;background-color:${color};border:2.5px solid #ffffff;${sombra}"></div>`;
}
