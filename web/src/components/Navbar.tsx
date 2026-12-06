"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import { fetchUserRole, getRouteForRole, type UserRole } from "@/lib/auth";

export function Navbar() {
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
      ? "Dashboard"
      : role === "jefe_cuadrilla" || role === "operario_poda"
      ? "Cuadrilla"
      : null;

  return (
    <header className="sticky top-0 z-50 border-b border-slate-200/90 bg-white/95 backdrop-blur-xs">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 px-4 sm:px-8">
        <Link
          href="/"
          aria-current={pathname === "/" ? "page" : undefined}
          className="text-base font-bold tracking-tight text-slate-900 hover:text-brand"
        >
          GuardaRed
        </Link>

        <nav
          aria-label="Navegación principal"
          className="flex items-center gap-3 text-xs font-medium text-slate-600 sm:gap-5 sm:text-sm"
        >
          <Link
            href="/"
            aria-current={pathname === "/" ? "page" : undefined}
            className={`transition hover:text-slate-900 ${
              pathname === "/" ? "font-semibold text-brand" : ""
            }`}
          >
            Inicio
          </Link>

          {workspaceLabel && workspaceHref !== "/" && (
            <Link
              href={workspaceHref}
              aria-current={pathname.startsWith(workspaceHref) ? "page" : undefined}
              className={`transition hover:text-slate-900 ${
                pathname.startsWith(workspaceHref)
                  ? "font-semibold text-brand"
                  : ""
              }`}
            >
              {workspaceLabel}
            </Link>
          )}

          {hasSession ? (
            <button
              type="button"
              onClick={handleSignOut}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Cerrar sesión</span>
            </button>
          ) : (
            <Link
              href="/#login-card"
              className="rounded-lg bg-navy px-3 py-1.5 text-xs font-semibold text-white transition hover:opacity-90"
            >
              Ingresar
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
