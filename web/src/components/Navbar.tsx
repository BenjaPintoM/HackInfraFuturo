"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut, Shield } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import { fetchUserRole, getRouteForRole, type UserRole } from "@/lib/auth";

/**
 * Barra superior única para la homepage, el seguimiento, la cuadrilla y el 404.
 * - `light`: fondo blanco (seguimiento, 404).
 * - `dark`: fondo navy (homepage sobre el hero, cuadrilla).
 * Con sesión no muestra "Inicio", porque `/` redirige al espacio del rol.
 */
export function Navbar({
  variant = "light",
  etiqueta,
  onIngresar,
}: {
  variant?: "light" | "dark";
  /** Texto junto al logotipo, p. ej. "Cuadrilla". */
  etiqueta?: string;
  /** Si se entrega, "Ingresar" ejecuta esto en vez de navegar (homepage). */
  onIngresar?: () => void;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [role, setRole] = useState<UserRole | null>(null);
  const [hasSession, setHasSession] = useState(false);

  useEffect(() => {
    let active = true;
    let supabase;
    try {
      supabase = getSupabaseClient();
    } catch {
      return;
    }

    async function syncSession() {
      const {
        data: { session },
      } = await supabase!.auth.getSession();
      if (!active) return;
      if (!session?.user?.id) {
        setHasSession(false);
        setRole(null);
        return;
      }
      setHasSession(true);
      const userRole = await fetchUserRole(session.user.id);
      if (active) setRole(userRole);
    }

    void syncSession();

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!active) return;
      if (!session?.user?.id) {
        setHasSession(false);
        setRole(null);
        return;
      }
      setHasSession(true);
      void fetchUserRole(session.user.id).then((r) => {
        if (active) setRole(r);
      });
    });

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, []);

  const handleSignOut = async () => {
    try {
      const supabase = getSupabaseClient();
      await supabase.auth.signOut();
    } catch {
      // Ignorar si no está configurado
    }
    setHasSession(false);
    setRole(null);
    router.replace("/");
  };

  const workspaceHref = getRouteForRole(role);
  const workspaceLabel =
    role === "admin_municipal" || role === "inspector_municipal"
      ? "Panel municipal"
      : role === "jefe_cuadrilla" || role === "operario_poda"
      ? "Órdenes"
      : null;

  const oscuro = variant === "dark";
  const enlace = oscuro
    ? "text-slate-300 hover:text-white"
    : "text-slate-600 hover:text-slate-900";
  const enlaceActivo = oscuro ? "text-white font-semibold" : "text-brand font-semibold";

  return (
    <header
      className={`sticky top-0 z-50 ${
        oscuro
          ? "bg-navy text-white"
          : "border-b border-slate-200 bg-white/95 text-slate-900 backdrop-blur-xs"
      }`}
    >
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 px-4 sm:px-8">
        <Link
          href={hasSession ? workspaceHref : "/"}
          className="flex min-h-11 shrink-0 items-center gap-2 whitespace-nowrap text-base font-bold tracking-tight"
        >
          <span
            className={`flex h-7 w-7 items-center justify-center rounded-md ${
              oscuro ? "border border-slate-600 bg-slate-800" : "bg-navy"
            }`}
          >
            <Shield className="h-4 w-4 text-white" aria-hidden="true" />
          </span>
          GuardaRed
          {etiqueta && (
            <span className={`hidden whitespace-nowrap text-sm font-medium sm:inline ${oscuro ? "text-slate-300" : "text-slate-600"}`}>
              · {etiqueta}
            </span>
          )}
        </Link>

        <nav aria-label="Navegación principal" className="flex items-center gap-1 text-sm font-medium sm:gap-3">
          {!hasSession && pathname !== "/" && (
            <Link href="/" className={`inline-flex min-h-11 items-center px-2 transition ${enlace}`}>
              Inicio
            </Link>
          )}

          {hasSession && workspaceLabel && !pathname.startsWith(workspaceHref) && (
            <Link
              href={workspaceHref}
              className={`inline-flex min-h-11 items-center px-2 transition ${enlace}`}
            >
              {workspaceLabel}
            </Link>
          )}
          {hasSession && workspaceLabel && pathname.startsWith(workspaceHref) && (
            <span aria-current="page" className={`hidden px-2 sm:inline ${enlaceActivo}`}>
              {workspaceLabel}
            </span>
          )}

          {hasSession ? (
            <button
              type="button"
              onClick={handleSignOut}
              className={`inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-xl px-3 text-sm font-semibold transition ${
                oscuro
                  ? "border border-slate-600 text-slate-100 hover:bg-slate-800"
                  : "border border-line-strong bg-white text-slate-800 hover:bg-slate-50"
              }`}
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              Cerrar sesión
            </button>
          ) : onIngresar ? (
            <button
              type="button"
              onClick={onIngresar}
              className={`inline-flex min-h-11 items-center rounded-xl px-4 text-sm font-semibold transition ${
                oscuro ? "border border-slate-600 text-white hover:bg-slate-800" : "bg-navy text-white hover:bg-slate-800"
              }`}
            >
              Ingresar
            </button>
          ) : (
            <Link
              href="/#login-card"
              className={`inline-flex min-h-11 items-center rounded-xl px-4 text-sm font-semibold transition ${
                oscuro ? "border border-slate-600 text-white hover:bg-slate-800" : "bg-navy text-white hover:bg-slate-800"
              }`}
            >
              Ingresar
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
