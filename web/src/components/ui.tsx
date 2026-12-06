import React from "react";
import {
  ETIQUETA_ESTADO,
  type EstadoTicket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";

export function Button({
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "whatsapp";
}) {
  const styles = {
    primary: "bg-[#0057ff] text-white hover:bg-[#0044cc]",
    secondary: "bg-white text-slate-900 border border-slate-300 hover:bg-slate-50",
    danger: "bg-[#dc2626] text-white hover:bg-red-700",
    whatsapp: "bg-[#15803d] text-white hover:bg-[#166534]",
  };

  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-3 text-sm font-semibold transition-colors disabled:opacity-50 ${styles[variant]} ${className}`}
      {...props}
    />
  );
}

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`rounded-2xl border border-slate-200 bg-white p-6 shadow-xs ${className}`}>
      {children}
    </div>
  );
}

export function RiskBadge({ nivel }: { nivel: NivelRiesgo | null }) {
  if (!nivel) {
    return (
      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
        Pendiente
      </span>
    );
  }

  const config: Record<NivelRiesgo, { label: string; classes: string }> = {
    bajo: { label: "Riesgo Bajo", classes: "bg-green-100 text-[#16a34a]" },
    medio: { label: "Riesgo Medio", classes: "bg-amber-100 text-[#f59e0b]" },
    critico: { label: "Riesgo Crítico", classes: "bg-red-100 text-[#dc2626]" },
  };

  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${config[nivel].classes}`}>
      {config[nivel].label}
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