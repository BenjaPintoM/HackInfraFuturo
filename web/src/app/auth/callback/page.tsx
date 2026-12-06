"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getSupabaseClient } from "@/lib/supabase";
import { fetchUserRole, getRouteForRole } from "@/lib/auth";

export default function AuthCallbackPage() {
  const router = useRouter();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function completeAuth() {
      try {
        const supabase = getSupabaseClient();
        const params = new URLSearchParams(window.location.search);
        const code = params.get("code");
        const errorParam =
          params.get("error_description") || params.get("error");

        if (errorParam) {
          throw new Error(errorParam);
        }

        if (code) {
          const { error } = await supabase.auth.exchangeCodeForSession(code);
          if (error) throw error;
        }

        const {
          data: { session },
          error: sessionError,
        } = await supabase.auth.getSession();

        if (sessionError) throw sessionError;

        if (session?.user) {
          const role = await fetchUserRole(session.user.id);
          if (!active) return;
          router.replace(getRouteForRole(role));
          return;
        }

        // Espera breve por si el cliente procesa tokens del fragmento (#access_token)
        const {
          data: { subscription },
        } = supabase.auth.onAuthStateChange(async (_event, nextSession) => {
          if (!active || !nextSession?.user) return;
          subscription.unsubscribe();
          const role = await fetchUserRole(nextSession.user.id);
          if (!active) return;
          router.replace(getRouteForRole(role));
        });

        setTimeout(() => {
          if (!active) return;
          subscription.unsubscribe();
          setErrorMsg(
            "El enlace de acceso expiró o ya fue utilizado. Solicita uno nuevo desde el inicio.",
          );
        }, 4000);
      } catch (err) {
        if (!active) return;
        const message =
          err instanceof Error
            ? err.message
            : "No pudimos validar tu enlace de acceso.";
        setErrorMsg(message);
      }
    }

    completeAuth();
    return () => {
      active = false;
    };
  }, [router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-5">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 text-center shadow-xs">
        {errorMsg ? (
          <>
            <h1 className="text-lg font-bold text-slate-900">
              No pudimos iniciar sesión
            </h1>
            <p className="mt-2 text-sm text-slate-600">{errorMsg}</p>
            <Link
              href="/"
              className="mt-5 inline-flex w-full items-center justify-center rounded-xl bg-brand py-3 text-sm font-semibold text-white transition hover:bg-brand-hover"
            >
              Volver al inicio
            </Link>
          </>
        ) : (
          <>
            <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-brand" />
            <h1 className="mt-4 text-base font-semibold text-slate-900">
              Verificando tu acceso...
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Te estamos redirigiendo según tu perfil institucional.
            </p>
          </>
        )}
      </div>
    </main>
  );
}
