import { getSupabaseClient } from "./supabase";

export type UserRole =
  | "ciudadano"
  | "inspector_municipal"
  | "admin_municipal"
  | "jefe_cuadrilla"
  | "operario_poda";

export function getRouteForRole(role: UserRole | null | undefined): string {
  switch (role) {
    case "admin_municipal":
    case "inspector_municipal":
      return "/dashboard";
    case "jefe_cuadrilla":
    case "operario_poda":
      return "/cuadrilla";
    default:
      return "/";
  }
}

export async function fetchUserRole(userId: string): Promise<UserRole | null> {
  const supabase = getSupabaseClient();
  const { data, error } = await supabase
    .from("profiles")
    .select("role")
    .eq("id", userId)
    .maybeSingle();

  if (error || !data?.role) {
    return null;
  }
  return data.role as UserRole;
}

export async function sendMagicLinkOrOtp(email: string): Promise<void> {
  const supabase = getSupabaseClient();
  const emailRedirectTo =
    typeof window !== "undefined"
      ? `${window.location.origin}/auth/callback`
      : undefined;

  const { error } = await supabase.auth.signInWithOtp({
    email: email.trim().toLowerCase(),
    options: {
      shouldCreateUser: false,
      emailRedirectTo,
    },
  });

  if (error) {
    throw error;
  }
}

export async function verifyEmailOtp(
  email: string,
  token: string,
): Promise<UserRole | null> {
  const supabase = getSupabaseClient();
  const { data, error } = await supabase.auth.verifyOtp({
    email: email.trim().toLowerCase(),
    token: token.trim(),
    type: "email",
  });

  if (error) {
    throw error;
  }

  const userId = data.user?.id ?? data.session?.user?.id;
  if (!userId) {
    return null;
  }
  return fetchUserRole(userId);
}
