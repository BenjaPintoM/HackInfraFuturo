import Link from "next/link";

export type FilaRanking = {
  posicion: number;
  alias: string;
  nivel: string;
  puntos: number;
};

type Props = {
  filas: FilaRanking[];
};

export default function TarjetaRanking({ filas }: Props) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-bold text-ink">Ranking de tu barrio</h2>
        <Link href="/recompensas" className="text-xs font-semibold text-brand hover:underline">
          Cómo sumar
        </Link>
      </div>
      {filas.length === 0 ? (
        <p className="mt-3 text-sm text-slate-500">Aún no hay vecinos en el ranking.</p>
      ) : (
        <ol className="mt-3 divide-y divide-slate-100">
          {filas.map((f) => (
            <li key={`${f.posicion}-${f.alias}`} className="flex items-center gap-3 py-2">
              <span className="w-6 text-sm font-bold text-slate-500">{f.posicion}</span>
              <span className="flex-1">
                <span className="block text-sm font-bold text-ink">{f.alias}</span>
                <span className="block text-xs text-slate-500">{f.nivel}</span>
              </span>
              <span className="text-sm font-bold text-green-800">{f.puntos} pts</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
