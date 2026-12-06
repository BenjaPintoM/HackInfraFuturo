import Link from "next/link";

export function Navbar() {
  return (
    <header className="sticky top-0 z-50 border-b border-slate-200 bg-white">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5 sm:px-8">
        <Link href="/" className="text-base font-bold tracking-tight text-slate-900">
          GuardaRed
        </Link>

        <nav className="flex items-center gap-4 text-xs font-medium text-slate-600 sm:text-sm">
          <Link href="/ticket/42" className="hover:text-slate-900">
            Seguimiento
          </Link>
          <Link href="/dashboard" className="hover:text-slate-900">
            Municipalidad
          </Link>
          <Link href="/cuadrilla" className="hover:text-slate-900">
            Cuadrilla
          </Link>
        </nav>
      </div>
    </header>
  );
}