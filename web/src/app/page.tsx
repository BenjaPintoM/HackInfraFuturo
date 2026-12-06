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
import { Navbar } from "@/components/Navbar";
import { Button, clasesBoton } from "@/components/ui";
import { prefiereMenosMovimiento } from "@/lib/mapa";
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
    el?.scrollIntoView({ behavior: prefiereMenosMovimiento() ? "auto" : "smooth" });
    document.getElementById("login-email")?.focus({ preventScroll: true });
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

  const claseInput = (conError: boolean) =>
    `w-full rounded-xl border bg-white px-4 py-3 text-sm text-slate-900 placeholder:text-slate-500 focus:border-brand ${
      conError ? "border-riesgo-critico" : "border-line-strong"
    }`;

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <Navbar variant="dark" onIngresar={scrollToLogin} />
      <section className="bg-navy text-white">
        <div className="mx-auto max-w-6xl px-5 pt-6 pb-12 sm:px-8 sm:pt-10 sm:pb-16">
          <div className="max-w-3xl">
            <h1 className="text-3xl font-bold leading-tight tracking-tight text-white sm:text-4xl lg:text-[42px]">
              Avisa de una rama sobre los cables antes de que corte la luz
            </h1>
            <p className="mt-3 text-sm text-slate-300 sm:text-base">
              Envía un video por WhatsApp. La municipalidad evalúa el riesgo,
              despacha una cuadrilla de poda y puedes seguir tu reporte hasta
              que quede resuelto.
            </p>
          </div>
        </div>
      </section>

      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 sm:px-8 sm:py-10 space-y-6">
        <section
          aria-labelledby="titulo-reportar"
          className="rounded-2xl border border-emerald-200 bg-whatsapp-soft p-5 sm:p-7"
        >
          <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
            <div className="flex-1 space-y-3">
              <h2 id="titulo-reportar" className="text-base font-bold text-slate-900">
                Reporta un riesgo en tu calle
              </h2>

              {hasWhatsappConfigured ? (
                <a
                  href={whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={clasesBoton("whatsapp", "w-full py-3")}
                >
                  Reportar por WhatsApp
                </a>
              ) : (
                <div
                  aria-disabled="true"
                  className="flex min-h-11 w-full cursor-not-allowed items-center justify-center rounded-xl bg-slate-300 px-6 py-3 text-sm font-semibold text-slate-700"
                >
                  Reportar por WhatsApp (no disponible)
                </div>
              )}

              <p className="text-sm text-slate-700">
                {hasWhatsappConfigured
                  ? "Graba un video corto de la rama y comparte tu ubicación. Te responderemos con un número de ticket."
                  : "El número de WhatsApp aún no está configurado en esta instalación."}
              </p>

              <Link
                href="/recompensas"
                className="inline-flex min-h-11 items-center text-sm font-semibold text-whatsapp hover:underline"
              >
                Cómo ganar puntos →
              </Link>
            </div>

            <div className="hidden items-center gap-3.5 rounded-xl border border-emerald-200/80 bg-white p-3 md:flex md:shrink-0">
              <div className="rounded-lg bg-white p-1.5">
                <QRCodeSVG
                  value={hasWhatsappConfigured ? whatsappUrl : "https://guardared.cl/demo"}
                  size={72}
                  fgColor="#0f172a"
                  title="Código QR para abrir el chat de GuardaRed en WhatsApp"
                />
              </div>
              <div className="text-xs leading-snug text-slate-600">
                <p className="font-semibold text-slate-800">
                  {hasWhatsappConfigured ? "¿Estás en el computador?" : "QR de demostración"}
                </p>
                <p>
                  {hasWhatsappConfigured ? "Escanea con tu teléfono para abrir el chat" : "Sin número configurado"}
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs sm:p-7">
            <div>
              <div className="mb-3 inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-brand">
                <Search className="h-4 w-4" aria-hidden="true" />
              </div>
              <h2 className="text-lg font-bold text-slate-900">
                ¿Tienes un ticket?
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Revisa el estado de tu reporte con el número que te llegó por WhatsApp.
              </p>

              <form onSubmit={handleBuscarTicket} noValidate className="mt-5 space-y-3">
                <label htmlFor="ticket-id" className="sr-only">
                  Número de ticket
                </label>
                <div className="relative">
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-sm font-medium text-slate-500"
                  >
                    #
                  </span>
                  <input
                    id="ticket-id"
                    type="text"
                    inputMode="numeric"
                    autoComplete="off"
                    value={ticketId}
                    onChange={(e) => {
                      setTicketId(e.target.value);
                      if (ticketError) setTicketError(false);
                    }}
                    placeholder="Ej: 4092"
                    aria-invalid={ticketError}
                    aria-describedby={ticketError ? "ticket-error" : undefined}
                    className={`${claseInput(ticketError)} pl-8`}
                  />
                </div>
                {ticketError && (
                  <p id="ticket-error" role="alert" className="text-sm text-riesgo-critico">
                    Ingresa un número de ticket válido (solo dígitos).
                  </p>
                )}
                <Button type="submit" className="w-full">
                  Ver seguimiento
                </Button>
              </form>
            </div>

            <p className="mt-4 text-xs text-slate-600">
              No necesitas cuenta. Solo mostramos el estado y la ubicación, nunca tus datos personales.
            </p>
          </div>

          <div
            id="login-card"
            className="scroll-mt-20 flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs sm:p-7"
          >
            <div>
              <div className="mb-3 inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-brand">
                <Building2 className="h-4 w-4" aria-hidden="true" />
              </div>
              <h2 className="text-lg font-bold text-slate-900">
                Acceso para equipos
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Municipalidades y empresas contratistas. Te enviamos un enlace al correo; no usamos contraseñas.
              </p>

              {authStep === "email" ? (
                <form onSubmit={handleSendMagicLink} noValidate className="mt-5 space-y-3">
                  <label htmlFor="login-email" className="sr-only">
                    Correo institucional
                  </label>
                  <input
                    id="login-email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value);
                      if (authError) setAuthError(null);
                    }}
                    placeholder="Correo institucional"
                    aria-invalid={Boolean(authError)}
                    aria-describedby={authError ? "login-error" : undefined}
                    className={claseInput(Boolean(authError))}
                  />
                  {authError && (
                    <p id="login-error" role="alert" className="text-sm text-riesgo-critico">
                      {authError}
                    </p>
                  )}
                  <Button type="submit" variant="dark" disabled={authLoading} className="w-full">
                    {authLoading ? "Enviando enlace..." : "Enviar enlace de acceso"}
                  </Button>
                </form>
              ) : (
                <form onSubmit={handleVerifyOtp} noValidate className="mt-5 space-y-3">
                  {authMessage && (
                    <p role="status" className="rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                      {authMessage}
                    </p>
                  )}
                  <label htmlFor="login-otp" className="sr-only">
                    Código de 6 dígitos
                  </label>
                  <input
                    id="login-otp"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    value={otpCode}
                    onChange={(e) => {
                      setOtpCode(e.target.value.replace(/\D/g, ""));
                      if (authError) setAuthError(null);
                    }}
                    placeholder="Código de 6 dígitos (opcional)"
                    aria-invalid={Boolean(authError)}
                    aria-describedby={authError ? "login-error" : undefined}
                    className={`${claseInput(Boolean(authError))} tracking-widest placeholder:tracking-normal`}
                  />
                  {authError && (
                    <p id="login-error" role="alert" className="text-sm text-riesgo-critico">
                      {authError}
                    </p>
                  )}
                  <Button type="submit" variant="dark" disabled={authLoading} className="w-full">
                    {authLoading ? "Verificando..." : "Verificar código"}
                  </Button>
                  <button
                    type="button"
                    onClick={() => {
                      setAuthStep("email");
                      setOtpCode("");
                      setAuthError(null);
                      setAuthMessage(null);
                    }}
                    className="inline-flex min-h-11 w-full items-center justify-center text-sm font-medium text-slate-600 hover:text-slate-900"
                  >
                    Usar otro correo
                  </button>
                </form>
              )}
            </div>

            <p className="mt-4 text-xs text-slate-600">
              Las cuentas se crean por invitación de la municipalidad.
            </p>
          </div>
        </section>

        <TarjetaRanking filas={ranking} />
      </main>
    </div>
  );
}
