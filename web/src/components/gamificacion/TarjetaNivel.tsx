import { ShieldCheck } from "lucide-react";
import { progresoNivel } from "@/lib/gamificacion";

type Props = {
  alias: string;
  puntos: number;
};

export default function TarjetaNivel({ alias, puntos }: Props) {
  const progreso = progresoNivel(puntos);
  return (
    <section className="rounded-2xl bg-navy p-5 text-white">
      <div className="flex items-center gap-3">
        <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-green-900 text-lima">
          <ShieldCheck className="h-6 w-6" aria-hidden="true" />
        </span>
        <div>
          <p className="text-xl font-bold">{alias}</p>
          <p className="text-sm font-semibold text-lima">{progreso.actual}</p>
        </div>
      </div>

      <p className="mt-5 flex items-baseline gap-2">
        <span className="text-5xl font-extrabold">{puntos}</span>
        <span className="text-xs font-bold tracking-wide text-slate-300">PTS TOTALES</span>
      </p>

      <div
        role="progressbar"
        aria-label="Avance al siguiente nivel"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progreso.porcentaje}
        className="mt-4 h-2 overflow-hidden rounded-full bg-slate-700"
      >
        <div
          className="h-full rounded-full bg-lima"
          style={{ width: `${progreso.porcentaje}%` }}
        />
      </div>
      <p className="mt-3 text-sm text-slate-200">
        {progreso.siguiente
          ? `Te faltan ${progreso.faltan} pts para ${progreso.siguiente}`
          : "Alcanzaste el nivel máximo"}
      </p>
    </section>
  );
}
