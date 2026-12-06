/** Enlace wa.me al número del bot. Devuelve null si no hay número configurado. */
export function enlaceWhatsApp(texto?: string): string | null {
  const numero = (process.env.NEXT_PUBLIC_WHATSAPP_NUMBER ?? "").replace(/\D/g, "");
  if (!numero) return null;
  return texto
    ? `https://wa.me/${numero}?text=${encodeURIComponent(texto)}`
    : `https://wa.me/${numero}`;
}
