"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { Search, Building2, CheckCircle2 } from "lucide-react";

export default function HomePage() {
  const router = useRouter();
  const [ticketId, setTicketId] = useState("");
  const [email, setEmail] = useState("");
  const [magicLinkSent, setMagicLinkSent] = useState(false);

  const whatsappNumber = process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || "";
  const hasWhatsappConfigured = Boolean(whatsappNumber);
  const whatsappUrl = hasWhatsappConfigured
    ? `https://wa.me/${whatsappNumber}?text=${encodeURIComponent(
        "Hola GuardaRed, quiero reportar una rama cerca del tendido eléctrico."
      )}`
    : "#";

  const handleBuscarTicket = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanId = ticketId.trim().replace(/^#/, "");
    if (!cleanId) return;
    router.push(`/ticket/${cleanId}`);
  };

  const handleEnviarEnlace = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) return;
    // TODO: Conectar con supabase.auth.signInWithOtp({ email })
    setMagicLinkSent(true);
  };

  const scrollToLogin = () => {
    const el = document.getElementById("login-card");
    el?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#f8fafc]">
      {/* HERO OSCURO */}
      <section className="bg-[#0B1220] text-white">
        <div className="mx-auto max-w-6xl px-5 pt-6 pb-14 sm:px-8 sm:pt-8 sm:pb-16">
          {/* Barra superior */}
          <header className="flex items-center justify-between">
            <span className="text-lg font-bold tracking-tight text-white">
              GuardaRed
            </span>
            <button
              onClick={scrollToLogin}
              className="rounded-lg border border-slate-700 bg-slate-800/70 px-4 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
            >
              Ingresar
            </button>
          </header>

          {/* Título principal */}
          <div className="mt-10 max-w-3xl sm:mt-14">
            <p className="text-[11px] font-semibold tracking-widest text-emerald-400 uppercase">
              INTELIGENCIA TERRITORIAL / CHILE
            </p>
            <h1 className="mt-3 text-3xl font-bold leading-tight tracking-tight text-white sm:text-4xl lg:text-[42px]">
              Prevención inteligente de cortes eléctricos mediante IA
            </h1>
            <p className="mt-3 text-sm text-slate-300 sm:text-base">
              Del primer reporte en terreno a la poda verificada.
            </p>
          </div>
        </div>
      </section>

      {/* CONTENIDO PRINCIPAL */}
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 sm:px-8 sm:py-10 space-y-6">
        {/* BANNER WHATSAPP (PARA VECINAS Y VECINOS) */}
        <section className="rounded-2xl border border-emerald-200 bg-[#EAF6EE] p-5 sm:p-7">
          <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
            <div className="flex-1 space-y-3">
              <p className="text-[11px] font-bold tracking-wider text-[#15803D] uppercase">
                PARA VECINAS Y VECINOS
              </p>

              <a
                href={whatsappUrl}
                target={hasWhatsappConfigured ? "_blank" : undefined}
                rel="noopener noreferrer"
                className="flex w-full items-center justify-center rounded-xl bg-[#15803D] px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#166534]"
              >
                Reportar un riesgo por WhatsApp
              </a>

              <p className="text-xs text-slate-600">
                Envía un video y tu ubicación desde WhatsApp.
              </p>
            </div>

            {/* Bloque QR */}
            <div className="flex items-center gap-3.5 rounded-xl border border-emerald-200/80 bg-white/80 p-3 md:shrink-0">
              <div className="rounded-lg bg-white p-1.5 shadow-xs">
                <QRCodeSVG
                  value={hasWhatsappConfigured ? whatsappUrl : "https://guardared.cl/demo"}
                  size={64}
                  fgColor="#0f172a"
                />
              </div>
              <div className="text-[11px] leading-snug text-slate-600">
                <p className="font-semibold text-slate-800">
                  {hasWhatsappConfigured ? "Escanea para reportar" : "QR de demostración"}
                </p>
                <p className="text-slate-500">
                  {hasWhatsappConfigured ? "Abre chat directo" : "Sin número configurado"}
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* GRID DE 2 COLUMNAS: SEGUIMIENTO E INGRESO INSTITUCIONAL */}
        <section className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {/* Tarjeta Izquierda: ¿Tienes un ticket? */}
          <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-7">
            <div>
              <div className="mb-3 inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-[#0057FF]">
                <Search className="h-4 w-4" />
              </div>
              <h2 className="text-lg font-bold text-slate-900">
                ¿Tienes un ticket?
              </h2>
              <p className="mt-1 text-xs text-slate-500 sm:text-sm">
                Revisa el estado de tu reporte con el número que te llegó por WhatsApp.
              </p>

              <form onSubmit={handleBuscarTicket} className="mt-5 space-y-3">
                <div className="relative">
                  <span className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-sm font-medium text-slate-400">
                    #
                  </span>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={ticketId}
                    onChange={(e) => setTicketId(e.target.value)}
                    placeholder="Ej: 4092"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 py-3 pl-8 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-[#0057FF] focus:bg-white focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-xl bg-[#0057FF] py-3 text-sm font-semibold text-white transition hover:bg-[#0044cc]"
                >
                  Ver seguimiento
                </button>
              </form>
            </div>

            <p className="mt-4 text-[11px] text-slate-400">
              No necesitas cuenta. Solo mostramos el estado y la ubicación, nunca tus datos personales.
            </p>
          </div>

          {/* Tarjeta Derecha: Iniciar sesión */}
          <div
            id="login-card"
            className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-7"
          >
            <div>
              <div className="mb-3 inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-[#0057FF]">
                <Building2 className="h-4 w-4" />
              </div>
              <h2 className="text-lg font-bold text-slate-900">
                Iniciar sesión
              </h2>
              <p className="mt-1 text-xs text-slate-500 sm:text-sm">
                Acceso para municipalidades y empresas contratistas.
              </p>

              {magicLinkSent ? (
                <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
                  <div className="flex items-center gap-2 font-semibold">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    Enlace de acceso enviado
                  </div>
                  <p className="mt-1 text-emerald-700">
                    Revisa la bandeja de <strong>{email}</strong> para ingresar sin contraseña.
                  </p>
                  <button
                    type="button"
                    onClick={() => setMagicLinkSent(false)}
                    className="mt-2 font-semibold text-emerald-800 underline"
                  >
                    Usar otro correo
                  </button>
                </div>
              ) : (
                <form onSubmit={handleEnviarEnlace} className="mt-5 space-y-3">
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Correo electrónico"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-[#0057FF] focus:bg-white focus:outline-none"
                  />
                  <button
                    type="submit"
                    className="w-full rounded-xl bg-[#0057FF] py-3 text-sm font-semibold text-white transition hover:bg-[#0044cc]"
                  >
                    Enviar enlace de acceso
                  </button>
                </form>
              )}
            </div>

            <p className="mt-4 text-[11px] text-slate-400">
              Sin contraseñas. Las cuentas se crean por invitación.
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}