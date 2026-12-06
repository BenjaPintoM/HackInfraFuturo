#!/usr/bin/env bash
# Uso de color: tokens @theme del proyecto vs paleta por defecto de Tailwind vs hex sueltos.
# Uso: bash tokens.sh <ruta a web/src>
cd "${1:-.}"
P='(bg|text|border|ring|fill|stroke|outline|from|to|via|divide|placeholder|decoration|accent|caret)'
T=$(grep -oE -- '--color-[a-z-]+' app/globals.css | sed 's/--color-//' | sort -u | paste -sd'|')
echo "tokens del proyecto: $(grep -rhoE "$P-($T)(/[0-9]+)?\b" '--include=*.tsx' app components | wc -l)"
echo "paleta Tailwind por defecto: $(grep -rhoE "$P-(slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-[0-9]{2,3}(/[0-9]+)?\b" '--include=*.tsx' app components | wc -l)"
echo "hex sueltos en clases: $(grep -rhoE "$P-\[#[0-9a-fA-F]+\]" '--include=*.tsx' app components | wc -l)"
echo "--- familias de la paleta por defecto más usadas"
grep -rhoE "$P-(slate|gray|red|orange|amber|yellow|green|emerald|teal|sky|blue|indigo)-[0-9]{2,3}" '--include=*.tsx' app components | sed -E 's/^[a-z]+-//; s/-[0-9]+$//' | sort | uniq -c | sort -rn
echo "--- tamaños de texto"
grep -rhoE 'text-(\[[0-9.]+px\]|xs|sm|base|lg|xl|2xl|3xl|4xl|5xl)' '--include=*.tsx' app components | sort | uniq -c | sort -rn
echo "--- radios"
grep -rhoE 'rounded(-[a-z0-9]+|-\[[^]]+\])?\b' '--include=*.tsx' app components | sort | uniq -c | sort -rn
echo "--- sombras"
grep -rhoE 'shadow(-[a-z0-9]+|-\[[^]]+\])?\b' '--include=*.tsx' app components | sort | uniq -c | sort -rn
echo "--- texto slate-400 (falla AA sobre blanco)"
grep -rhoE 'text-slate-400\b' '--include=*.tsx' app components | wc -l
echo "--- estilos de foco declarados"
grep -rhoE '(focus|focus-visible):[a-z0-9-]+' '--include=*.tsx' app components | sort | uniq -c | sort -rn | head
echo "--- outline-none / focus:outline-none"
grep -rhoE '(focus:)?outline-none' '--include=*.tsx' app components | sort | uniq -c
