import type { InsigniaCodigo } from "@/lib/gamificacion";

/**
 * Forma que usa la vista del perfil. Cuando exista PerfilVecino en contracts/
 * (issue #61, backend), reemplazar estos tipos por los del contrato.
 * El teléfono nunca forma parte del perfil.
 */
export type InsigniaPerfil = {
  codigo: InsigniaCodigo;
  desbloqueada: boolean;
  /** Texto de progreso o dato extra, ej. "0 de 3 podas" o "Ráfaga de 60 km/h". */
  detalle?: string;
};

export type AporteHistorial = {
  ticket_id: number;
  descripcion: string;
  puntos: number;
};

export type PerfilVecinoVista = {
  alias: string;
  comuna: string | null;
  puntos: number;
  insignias: InsigniaPerfil[];
  historial: AporteHistorial[];
};

export type ResultadoPerfil =
  | { estado: "ok"; perfil: PerfilVecinoVista }
  | { estado: "no_encontrado" }
  | { estado: "error" };

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Perfiles de ejemplo para la demo y para probar estados de la pantalla. */
const PERFILES_DEMO = new Map<string, PerfilVecinoVista>([
  [
    "demo",
    {
      alias: "Vecino 7K2P",
      comuna: "San Joaquín",
      puntos: 50,
      insignias: [
        { codigo: "primer_reporte", desbloqueada: true },
        { codigo: "primer_reporte_critico", desbloqueada: true },
        { codigo: "previsor", desbloqueada: true, detalle: "Ráfaga de 60 km/h" },
        { codigo: "podas_logradas", desbloqueada: false, detalle: "0 de 3 podas" },
      ],
      historial: [
        { ticket_id: 4092, descripcion: "Aceptado por IA + bono crítico", puntos: 25 },
        { ticket_id: 4021, descripcion: "Aceptado por IA + bono medio", puntos: 15 },
        { ticket_id: 3998, descripcion: "Aceptado por IA", puntos: 10 },
      ],
    },
  ],
  [
    "demo-nuevo",
    {
      alias: "Vecino A1B2",
      comuna: "San Joaquín",
      puntos: 0,
      insignias: [
        { codigo: "primer_reporte", desbloqueada: false },
        { codigo: "primer_reporte_critico", desbloqueada: false },
        { codigo: "previsor", desbloqueada: false },
        { codigo: "podas_logradas", desbloqueada: false, detalle: "0 de 3 podas" },
      ],
      historial: [],
    },
  ],
  [
    "demo-oro",
    {
      alias: "Vecino Z9Y8",
      comuna: "San Joaquín",
      puntos: 420,
      insignias: [
        { codigo: "primer_reporte", desbloqueada: true },
        { codigo: "primer_reporte_critico", desbloqueada: true },
        { codigo: "previsor", desbloqueada: true, detalle: "Ráfaga de 72 km/h" },
        { codigo: "podas_logradas", desbloqueada: true, detalle: "3 de 3 podas" },
      ],
      historial: [
        { ticket_id: 4110, descripcion: "Poda verificada", puntos: 20 },
        { ticket_id: 4110, descripcion: "Aceptado por IA + bono crítico", puntos: 25 },
        { ticket_id: 4087, descripcion: "Co-reporte validado", puntos: 3 },
      ],
    },
  ],
]);

export function esTokenDemo(token: string): boolean {
  return PERFILES_DEMO.has(token);
}

/**
 * Único punto de acceso a los datos del perfil.
 * Tokens "demo*" devuelven datos de ejemplo; el resto consulta
 * GET /api/vecinos/perfil/{token} del backend.
 */
export async function obtenerPerfil(token: string): Promise<ResultadoPerfil> {
  const demo = PERFILES_DEMO.get(token);
  if (demo) return { estado: "ok", perfil: demo };

  try {
    const res = await fetch(`${API_URL}/api/vecinos/perfil/${encodeURIComponent(token)}`, {
      cache: "no-store",
    });
    if (res.status === 404) return { estado: "no_encontrado" };
    if (!res.ok) return { estado: "error" };
    const perfil = (await res.json()) as PerfilVecinoVista;
    return { estado: "ok", perfil };
  } catch {
    return { estado: "error" };
  }
}

export type FilaRankingApi = {
  posicion: number;
  alias: string;
  nivel: string;
  puntos: number;
};

/**
 * GET /api/vecinos/ranking?comuna_id= → top por alias (sin teléfonos).
 * Si el endpoint no existe todavía o falla, devuelve [] y la home no se rompe.
 */
export async function obtenerRanking(comunaId?: number): Promise<FilaRankingApi[]> {
  try {
    const query = comunaId ? `?comuna_id=${comunaId}` : "";
    const res = await fetch(`${API_URL}/api/vecinos/ranking${query}`);
    if (!res.ok) return [];
    const data: unknown = await res.json();
    return Array.isArray(data) ? (data as FilaRankingApi[]).slice(0, 5) : [];
  } catch {
    return [];
  }
}
