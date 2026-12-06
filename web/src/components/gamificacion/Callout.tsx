import type { ReactNode } from "react";

type Props = {
  variant: "green" | "blue";
  titulo: string;
  children: ReactNode;
};

const ESTILOS = {
  green: "bg-green-50 text-green-900",
  blue: "bg-blue-50 text-blue-900",
} as const;

export default function Callout({ variant, titulo, children }: Props) {
  return (
    <section className={`rounded-xl p-4 ${ESTILOS[variant]}`}>
      <h2 className="text-base font-bold">{titulo}</h2>
      <div className="mt-1 space-y-2 text-sm leading-relaxed">{children}</div>
    </section>
  );
}
