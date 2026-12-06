import { Leaf, Star, Wind, Zap, type LucideIcon } from "lucide-react";
import type { InsigniaCodigo } from "@/lib/gamificacion";

const ICONOS: Record<InsigniaCodigo, LucideIcon> = {
  primer_reporte: Star,
  primer_reporte_critico: Zap,
  previsor: Wind,
  podas_logradas: Leaf,
};

const FONDO_ICONO: Record<InsigniaCodigo, string> = {
  primer_reporte: "bg-green-100 text-green-800",
  primer_reporte_critico: "bg-amber-100 text-amber-700",
  previsor: "bg-blue-100 text-blue-700",
  podas_logradas: "bg-green-100 text-green-800",
};

type Props = {
  codigo: InsigniaCodigo;
  nombre: string;
  /** Texto bajo el nombre cuando está bloqueada o tiene progreso (ej. "0 de 3 podas"). */
  detalle?: string;
  desbloqueada: boolean;
};

export default function InsigniaCard({ codigo, nombre, detalle, desbloqueada }: Props) {
  const Icono = ICONOS[codigo];
  return (
    <div
      className={`rounded-xl border border-slate-200 bg-white p-3 ${
        desbloqueada ? "" : "opacity-70"
      }`}
    >
      <span
        className={`flex h-10 w-10 items-center justify-center rounded-lg ${
          desbloqueada ? FONDO_ICONO[codigo] : "bg-slate-100 text-slate-400"
        }`}
      >
        <Icono className="h-5 w-5" aria-hidden="true" />
      </span>
      <p className="mt-3 text-sm font-bold text-ink">{nombre}</p>
      <p
        className={`mt-0.5 text-xs ${
          desbloqueada ? "text-green-800" : "text-slate-500"
        }`}
      >
        {desbloqueada ? "Desbloqueada" : (detalle ?? "Bloqueada")}
      </p>
    </div>
  );
}
