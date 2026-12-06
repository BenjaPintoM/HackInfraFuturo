import React from "react";
import {
  ETIQUETA_ESTADO,
  type EstadoTicket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";

type VarianteBoton = "primary" | "secondary" | "danger" | "whatsapp" | "dark";

const ESTILOS_BOTON: Record<VarianteBoton, string> = {
  primary: "bg-brand text-white hover:bg-brand-hover",
  secondary:
    "border border-line-strong bg-white text-slate-800 hover:bg-slate-50",
  danger: "bg-riesgo-critico text-white hover:bg-red-700",
  whatsapp: "bg-whatsapp text-white hover:bg-whatsapp-hover",
  dark: "bg-navy text-white hover:bg-slate-800",
};

/** Clases del botón del sistema, para usarlas también en <a> y <Link>. */
export function clasesBoton(
  variant: VarianteBoton = "primary",
  className = ""
): string {
  return `inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${ESTILOS_BOTON[variant]} ${className}`;
}

export function Button({
  variant = "primary",
  className = "",
  type = "button",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: VarianteBoton;
}) {
  return (
    <button type={type} className={clasesBoton(variant, className)} {...props} />
  );
}

export function Card({
  children,
  className = "",
  as: Tag = "div",
  superficie = true,
  ...props
}: React.HTMLAttributes<HTMLElement> & {
  as?: "div" | "section" | "article";
  /** false: sin fondo, borde ni relleno (las clases de Tailwind no se pisan entre sí). */
  superficie?: boolean;
}) {
  const base = superficie ? "rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs " : "";
  return (
    <Tag
      className={`${base}${className}`}
      {...props}
    >
      {children}
    </Tag>
  );
}

export const CLASES_RIESGO: Record<NivelRiesgo, string> = {
  bajo: "bg-riesgo-bajo text-white",
  medio: "bg-riesgo-medio text-slate-950",
  critico: "bg-riesgo-critico text-white",
};

export const ETIQUETA_RIESGO: Record<NivelRiesgo, string> = {
  bajo: "Riesgo bajo",
  medio: "Riesgo medio",
  critico: "Riesgo crítico",
};

export function RiskBadge({
  nivel,
  className = "",
}: {
  nivel: NivelRiesgo | null;
  className?: string;
}) {
  if (!nivel) {
    return (
      <span
        className={`inline-flex shrink-0 items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700 ${className}`}
      >
        Sin evaluar
      </span>
    );
  }
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-xs font-bold ${CLASES_RIESGO[nivel]} ${className}`}
    >
      {ETIQUETA_RIESGO[nivel]}
    </span>
  );
}

export function StatusBadge({ estado }: { estado: EstadoTicket }) {
  return (
    <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">
      {ETIQUETA_ESTADO[estado]}
    </span>
  );
}

/** Esqueleto de carga genérico para pantallas que esperan la sesión o los datos. */
export function PantallaCargando({ texto }: { texto: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-screen flex-col bg-surface-muted"
    >
      <div className="h-14 bg-navy" />
      <div className="mx-auto w-full max-w-5xl flex-1 space-y-4 p-5">
        <div className="h-7 w-48 animate-pulse rounded-lg bg-slate-200" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-20 animate-pulse rounded-2xl bg-slate-200" />
          ))}
        </div>
        <div className="h-72 animate-pulse rounded-2xl bg-slate-200" />
      </div>
      <span className="sr-only">{texto}</span>
    </div>
  );
}
