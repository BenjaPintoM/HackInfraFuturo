import Link from "next/link";

type Props = {
  ticketId: number;
  descripcion: string;
  puntos: number;
};

export default function FilaHistorial({ ticketId, descripcion, puntos }: Props) {
  return (
    <Link
      href={`/ticket/${ticketId}`}
      className="flex min-h-11 items-center justify-between gap-3 py-2"
    >
      <span>
        <span className="block text-sm font-bold text-ink">Ticket #{ticketId}</span>
        <span className="block text-xs text-slate-600">{descripcion}</span>
      </span>
      <span className="whitespace-nowrap text-sm font-bold text-green-800">
        + {puntos} <span className="text-xs font-normal text-slate-500">pts</span>
      </span>
    </Link>
  );
}
