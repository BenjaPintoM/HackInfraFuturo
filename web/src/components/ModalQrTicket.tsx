"use client";

import React, { useEffect, useMemo, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import {
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  MapPin,
  QrCode,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  ETIQUETA_ESTADO,
  type EstadoTicket,
  type NivelRiesgo,
} from "@/contracts/typescript/contrato";
import { RiskBadge } from "@/components/ui";

const FALLBACK_PUBLIC_ORIGIN = (
  process.env.NEXT_PUBLIC_SITE_URL ?? "https://guardared.vercel.app"
).replace(/\/$/, "");

interface ModalQrTicketProps {
  abierto: boolean;
  onCerrar: () => void;
  ticket: {
    id: number;
    estado: EstadoTicket;
    riesgo: NivelRiesgo | null;
    direccion: string | null;
    foto_antes_url: string | null;
    foto_despues_url: string | null;
    oficio_url: string | null;
  };
}

export function ModalQrTicket({
  abierto,
  onCerrar,
  ticket,
}: ModalQrTicketProps) {
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    if (!abierto) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCerrar();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [abierto, onCerrar]);

  const { urlCompleta, urlCorta, esLocal } = useMemo(() => {
    if (typeof window === "undefined") {
      const full = `${FALLBACK_PUBLIC_ORIGIN}/ticket/${ticket.id}`;
      return {
        urlCompleta: full,
        urlCorta: full.replace(/^https?:\/\//, ""),
        esLocal: false,
      };
    }
    const host = window.location.hostname;
    const local = host === "localhost" || host === "127.0.0.1";
    const base = local
      ? FALLBACK_PUBLIC_ORIGIN
      : window.location.origin.replace(/\/$/, "");
    const full = `${base}/ticket/${ticket.id}`;
    return {
      urlCompleta: full,
      urlCorta: full.replace(/^https?:\/\//, ""),
      esLocal: local,
    };
  }, [ticket.id]);

  if (!abierto) return null;

  const copiarEnlace = async () => {
    try {
      await navigator.clipboard.writeText(urlCompleta);
      setCopiado(true);
      window.setTimeout(() => setCopiado(false), 2000);
    } catch {
      // Silencioso si el navegador bloquea el portapapeles
    }
  };

  const tieneComparador = Boolean(
    ticket.foto_antes_url && ticket.foto_despues_url
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="titulo-modal-qr"
      onClick={onCerrar}
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy/80 p-4 backdrop-blur-xs"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3 bg-navy px-6 py-4 text-white">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand text-white">
              <QrCode className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-2xs font-semibold uppercase tracking-wider text-lima">
                Seguimiento en vivo · sin login
              </p>
              <h2 id="titulo-modal-qr" className="text-base font-bold">
                Escanea el Ticket #{ticket.id}
              </h2>
            </div>
          </div>

          <button
            type="button"
            onClick={onCerrar}
            aria-label="Cerrar código QR"
            className="flex h-9 w-9 items-center justify-center rounded-xl text-slate-300 transition hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-4 px-6 py-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex min-w-0 items-center gap-1.5 text-sm font-semibold text-slate-800">
              <MapPin
                className="h-4 w-4 shrink-0 text-brand"
                aria-hidden="true"
              />
              <span className="truncate">
                {ticket.direccion ?? `Reporte #${ticket.id}`}
              </span>
            </p>
            <div className="flex items-center gap-1.5">
              <RiskBadge nivel={ticket.riesgo} />
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                {ETIQUETA_ESTADO[ticket.estado]}
              </span>
            </div>
          </div>

          <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-slate-200 bg-slate-50 p-5">
            <div className="rounded-2xl bg-white p-3 shadow-sm ring-1 ring-slate-200">
              <QRCodeSVG
                value={urlCompleta}
                size={232}
                level="M"
                bgColor="#ffffff"
                fgColor="#0b1220"
                includeMargin={false}
              />
            </div>
            <p className="mt-3 font-mono text-xs font-semibold text-slate-700">
              {urlCorta}
            </p>
            {esLocal && (
              <p className="mt-1 text-center text-2xs text-slate-500">
                Apunta a producción para que cualquier celular pueda escanearlo.
              </p>
            )}
          </div>

          <ul className="space-y-1.5 rounded-xl bg-slate-50 px-3.5 py-3 text-xs text-slate-700">
            <li className="flex items-center gap-2">
              <CheckCircle2
                className="h-3.5 w-3.5 shrink-0 text-emerald-600"
                aria-hidden="true"
              />
              Ubicación y estado en tiempo real del reporte
            </li>
            {tieneComparador && (
              <li className="flex items-center gap-2">
                <CheckCircle2
                  className="h-3.5 w-3.5 shrink-0 text-emerald-600"
                  aria-hidden="true"
                />
                Comparador interactivo Antes / Después verificado por IA
              </li>
            )}
            <li className="flex items-center gap-2">
              <ShieldCheck
                className="h-3.5 w-3.5 shrink-0 text-brand"
                aria-hidden="true"
              />
              {ticket.oficio_url
                ? "Descarga directa del Oficio municipal (PDF) sin datos personales"
                : "Privacidad protegida: nunca expone teléfono ni datos del vecino"}
            </li>
          </ul>

          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={copiarEnlace}
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-line-strong bg-white px-3 text-sm font-semibold text-slate-800 transition hover:bg-slate-50"
            >
              {copiado ? (
                <>
                  <Check
                    className="h-4 w-4 text-emerald-600"
                    aria-hidden="true"
                  />
                  Copiado
                </>
              ) : (
                <>
                  <Copy className="h-4 w-4" aria-hidden="true" />
                  Copiar enlace
                </>
              )}
            </button>
            <a
              href={`/ticket/${ticket.id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-brand px-3 text-sm font-semibold text-white transition hover:bg-brand-hover"
            >
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
              Abrir caso
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
