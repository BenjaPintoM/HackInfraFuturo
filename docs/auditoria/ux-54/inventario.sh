#!/usr/bin/env bash
# Inventario UX de web/src. Uso: bash inventory.sh <ruta a web/src>
S=${1:-.}; cd "$S"
echo "## Rutas (page.tsx)"; find app -name page.tsx | sort
echo "## Componentes exportados y usos fuera de su archivo"
for f in components/*.tsx; do
  for c in $(grep -oE 'export (default )?function [A-Z][A-Za-z]+' "$f" | awk '{print $NF}'); do
    n=$(grep -rlw --include=*.tsx "$c" app components | grep -v "^$f$" | wc -l); echo "$c ($f): $n archivos"
  done
done
echo "## Tokens @theme definidos / usados (como clase *-token o var(--color-token))"
for t in $(grep -oE -- '--color-[a-z-]+' app/globals.css | sed 's/--color-//' | sort -u); do
  n=$(grep -rEo --include=*.tsx -- "-(${t})([/ \"'\`]|$)|--color-${t}\b" app components | wc -l); echo "$t: $n"
done
echo "## Colores hex crudos en .tsx"; grep -rEo --include=*.tsx '#[0-9a-fA-F]{3,8}\b' app components | wc -l
echo "## Clases arbitrarias de Tailwind con hex (p.ej. bg-[#...])"; grep -rEo --include=*.tsx '[a-z-]+-\[#[0-9a-fA-F]+\]' app components | wc -l
echo "## Hex arbitrarios más repetidos"; grep -rEoh --include=*.tsx '\[#[0-9a-fA-F]+\]' app components | sort | uniq -c | sort -rn | head -12
echo "## Otros valores arbitrarios (px/rem en [])"; grep -rEo --include=*.tsx '[a-z-]+-\[[0-9.]+(px|rem|%)\]' app components | wc -l
echo "## style={{...}} inline"; grep -rEc --include=*.tsx 'style=\{\{' app components | grep -v ':0$'
echo "## <button> crudos vs <Button> del sistema"
echo "raw <button: $(grep -rEo --include=*.tsx '<button\b' app components | wc -l)"; echo "<Button: $(grep -rEo --include=*.tsx '<Button\b' app components | wc -l)"
echo "## <Card> vs divs con rounded-2xl border bg-white"
echo "<Card: $(grep -rEo --include=*.tsx '<Card\b' app components | wc -l)"; echo "divs tipo card: $(grep -rEo --include=*.tsx 'rounded-2xl border[^\"]*bg-white' app components | wc -l)"
echo "## <header> propios por archivo"; grep -rEc --include=*.tsx '<header\b' app components | grep -v ':0$'
echo "## Uso de <Navbar"; grep -rEl --include=*.tsx '<Navbar' app
echo "## Estados por página (cargando / vacío / error)"
for f in $(find app -name page.tsx | sort); do
  l=$(grep -Eic 'cargando|loading|animate-spin|skeleton' "$f"); e=$(grep -Eic 'error' "$f"); v=$(grep -Eic 'no hay|sin tickets|vacío|ningún|ninguna|no se encontr' "$f")
  echo "$f  loading=$l error=$e vacio=$v"
done
echo "## Enlaces a IDs fijos (/ticket/<n>)"; grep -rEn --include=*.tsx '/ticket/[0-9]+' app components
echo "## console.* en código"; grep -rEc --include=*.tsx 'console\.(log|warn|error)' app components | grep -v ':0$'
echo "## <img> sin alt"; grep -rEn --include=*.tsx '<img\b' app components | grep -v 'alt=' | wc -l
