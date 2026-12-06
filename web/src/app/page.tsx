"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { Search, Building2 } from "lucide-react";
import {
  fetchUserRole,
  getRouteForRole,
  sendMagicLinkOrOtp,
  verifyEmailOtp,
} from "@/lib/auth";
import { getSupabaseClient } from "@/lib/supabase";
import Link from "next/link";
import TarjetaRanking from "@/components/gamificacion/TarjetaRanking";
import { obtenerRanking, type FilaRankingApi } from "@/lib/vecinos";

export default function HomePage() {
  const router = useRouter();
  const [ticketId, setTicketId] = useState("");
  const [ticketError, setTicketError] = useState(false);
  const [email, setEmail] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [authStep, setAuthStep] = useState<"email" | "sent">("email");
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authMessage, setAuthMessage] = useState<string | null>(null);

  const [ranking, setRanking] = useState<FilaRankingApi[]>([]);

  useEffect(() => {
    let activo = true;
    const comunaId = Number(process.env.NEXT_PUBLIC_COMUNA_ID) || undefined;
    obtenerRanking(comunaId).then((filas) => {
      if (activo) setRanking(filas);
    });
    return () => {
      activo = false;
    };
  }, []);

  const rawWhatsappNumber = process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || "";
  const cleanWhatsappNumber = rawWhatsappNumber.replace(/\D/g, "");
  const whatsappText =
    process.env.NEXT_PUBLIC_WHATSAPP_TEXTO ||
    "Hola GuardaRed, quiero reportar una rama cerca del tendido eléctrico.";

  const hasWhatsappConfigured = Boolean(cleanWhatsappNumber);

  useEffect(() => {
    let active = true;
    let supabase;
    try {
      supabase = getSupabaseClient();
    } catch {
      return;
    }

    async function checkExistingSession() {
      const {
        data: { session },
      } = await supabase!.auth.getSession();
      if (!active || !session?.user?.id) return;
      const role = await fetchUserRole(session.user.id);
      if (!active) return;
      const target = getRouteForRole(role);
      if (target !== "/") {
        router.replace(target);
      }
    }

    void checkExistingSession();
    return () => {
      active = false;
    };
  }, [router]);
  const whatsappUrl = hasWhatsappConfigured
    ? `https://wa.me/${cleanWhatsappNumber}?text=${encodeURIComponent(whatsappText)}`
    : "#";

  const handleBuscarTicket = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanId = ticketId.trim().replace(/^#/, "");
    if (!/^\d+$/.test(cleanId)) {
      setTicketError(true);
      return;
    }
    setTicketError(false);
    router.push(`/ticket/${cleanId}`);
  };

  const scrollToLogin = () => {
    const el = document.getElementById("login-card");
    el?.scrollIntoView({ behavior: "smooth" });
  };

  const handleSendMagicLink = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanEmail = email.trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setAuthError("Ingresa un correo electrónico válido.");
      return;
    }

    setAuthLoading(true);
    setAuthError(null);
    setAuthMessage(null);
    try {
      await sendMagicLinkOrOtp(cleanEmail);
      setAuthStep("sent");
      setAuthMessage(
        "Enviamos un enlace y código de acceso a tu correo. Haz clic en el enlace o ingresa el código de 6 dígitos.",
      );
    } catch (err) {
      const raw = err instanceof Error ? err.message : "";
      if (raw.toLowerCase().includes("signups not allowed")) {
        setAuthError(
          "Este correo no tiene una cuenta institucional invitada.",
        );
      } else if (raw.toLowerCase().includes("rate limit")) {
        setAuthError(
          "Se alcanzó el límite temporal de envíos. Usa el código/enlace de respaldo o intenta en unos minutos.",
        );
      } else {
        setAuthError(
          raw || "No pudimos enviar el enlace de acceso. Intenta nuevamente.",
        );
      }
    } finally {
      setAuthLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanCode = otpCode.trim();
    if (!/^\d{6}$/.test(cleanCode)) {
      setAuthError("Ingresa el código numérico de 6 dígitos.");
      return;
    }

    setAuthLoading(true);
    setAuthError(null);
    try {
      const role = await verifyEmailOtp(email, cleanCode);
      if (!role) {
        setAuthError(
          "Tu cuenta no tiene un rol asignado. Contacta al administrador.",
        );
        return;
      }
      router.push(getRouteForRole(role));
    } catch (err) {
      const raw = err instanceof Error ? err.message : "";
      setAuthError(
        raw || "Código inválido o expirado. Solicita un nuevo acceso.",
      );
    } finally {
      setAuthLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <section className="bg-navy text-white">
        <div className="mx-auto max-w-6xl px-5 pt-6 pb-14 sm:px-8 sm:pt-8 sm:pb-16">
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

      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 sm:px-8 sm:py-10 space-y-6">
        <section className="rounded-2xl border border-emerald-200 bg-[#EAF6EE] p-5 sm:p-7">
          <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
            <div className="flex-1 space-y-3">
              <p className="text-[11px] font-bold tracking-wider text-whatsapp uppercase">
                PARA VECINAS Y VECINOS
              </p>

              {hasWhatsappConfigured ? (
                <a
                  href={whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex w-full items-center justify-center rounded-xl bg-whatsapp px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#166534]"
                >
                  Reportar un riesgo por WhatsApp
                </a>
              ) : (
                <div
                  aria-disabled="true"
                  className="flex w-full cursor-not-allowed items-center justify-center rounded-xl bg-whatsapp/60 px-6 py-3.5 text-sm font-semibold text-white"
                >
                  Reportar un riesgo por WhatsApp
                </div>
              )}

              <p className="text-xs text-slate-600">
                {hasWhatsappConfigured
                  ? "Envía un video y tu ubicación desde WhatsApp."
                  : "Envía un video y tu ubicación desde WhatsApp (configura NEXT_PUBLIC_WHATSAPP_NUMBER para activar el enlace directo)."}
              </p>

              <Link
                href="/recompensas"
                className="inline-flex min-h-11 items-center text-xs font-semibold text-whatsapp hover:underline"
              >
                Cómo ganar puntos →
              </Link>
            </div>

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
                  {hasWhatsappConfigured ? "Abre el chat de GuardaRed" : "Sin número configurado"}
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-7">
            <div>
              <div className="mb-3 inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-brand">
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
                    onChange={(e) => {
                      setTicketId(e.target.value);
                      if (ticketError) setTicketError(false);
                    }}
                    placeholder="Ej: 4092"
                    className={`w-full rounded-xl border bg-slate-50 py-3 pl-8 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none ${
                      ticketError
                        ? "border-riesgo-critico focus:border-riesgo-critico"
                        : "border-slate-200 focus:border-brand"
                    }`}
                  />
                </div>
                {ticketError && (
                  <p className="text-xs text-riesgo-critico">
                    Ingresa un número de ticket válido (solo dígitos).
                  </p>
                )}
                <button
                  type="submit"
                  className="w-full rounded-xl bg-brand py-3 text-sm font-semibold text-white transition hover:bg-brand-hover"
                >
                  Ver seguimiento
                </button>
              </form>
            </div>

            <p className="mt-4 text-[11px] text-slate-400">
              No necesitas cuenta. Solo mostramos el estado y la ubicación, nunca tus datos personales.
            </p>
          </div>

          <div
            id="login-card"
            className="scroll-mt-24 flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-7"
          >
            <div>
              <div className="mb-3 flex items-center justify-between">
                <div className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-brand">
                  <Building2 className="h-4 w-4" />
                </div>
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
                  Sin contraseña
                </span>
              </div>
              <h2 className="text-lg font-bold text-slate-900">
                Iniciar sesión
              </h2>
              <p className="mt-1 text-xs text-slate-500 sm:text-sm">
                Acceso para municipalidades y empresas contratistas.
              </p>

              {authStep === "email" ? (
                <form onSubmit={handleSendMagicLink} className="mt-5 space-y-3">
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value);
                      if (authError) setAuthError(null);
                    }}
                    placeholder="Correo institucional"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand focus:bg-white focus:outline-none"
                  />
                  {authError && (
                    <p className="text-xs text-riesgo-critico">{authError}</p>
                  )}
                  <button
                    type="submit"
                    disabled={authLoading}
                    className="w-full rounded-xl bg-navy py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {authLoading
                      ? "Enviando enlace..."
                      : "Enviar enlace de acceso"}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleVerifyOtp} className="mt-5 space-y-3">
                  {authMessage && (
                    <p className="rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                      {authMessage}
                    </p>
                  )}
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    value={otpCode}
                    onChange={(e) => {
                      setOtpCode(e.target.value.replace(/\D/g, ""));
                      if (authError) setAuthError(null);
                    }}
                    placeholder="Código de 6 dígitos (opcional)"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm tracking-widest text-slate-900 placeholder:tracking-normal placeholder:text-slate-400 focus:border-brand focus:bg-white focus:outline-none"
                  />
                  {authError && (
                    <p className="text-xs text-riesgo-critico">{authError}</p>
                  )}
                  <button
                    type="submit"
                    disabled={authLoading}
                    className="w-full rounded-xl bg-navy py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {authLoading ? "Verificando..." : "Verificar código"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAuthStep("email");
                      setOtpCode("");
                      setAuthError(null);
                      setAuthMessage(null);
                    }}
                    className="w-full text-xs font-medium text-slate-500 hover:text-slate-700"
                  >
                    Usar otro correo
                  </button>
                </form>
              )}
            </div>

            <p className="mt-4 text-[11px] text-slate-400">
              Sin contraseñas. Las cuentas se crean por invitación.
            </p>
          </div>
        </section>

        <TarjetaRanking filas={ranking} />
      </main>
    </div>
  );
}
