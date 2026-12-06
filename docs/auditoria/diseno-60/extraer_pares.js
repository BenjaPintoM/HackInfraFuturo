// Pegar en la consola del navegador en cada vista. Devuelve los pares texto/fondo visibles
// con el color resuelto (Tailwind v4 usa oklch), en el formato de color_contrast_checker.py.
(() => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  const rgba = c => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1); const d = cx.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (f, b) => [0, 1, 2].map(i => f[i] * f[3] + b[i] * (1 - f[3])).concat(1);
  const hex = c => '#' + c.slice(0, 3).map(x => Math.round(x).toString(16).padStart(2, '0')).join('');
  const bgOf = el => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.backgroundImage !== 'none' && !/url\(/.test(s.backgroundImage)) return null; // degradados: revisar a mano
      const c = rgba(s.backgroundColor);
      if (c[3] > 0) { layers.push(c); if (c[3] >= 1) break; }
    }
    let base = [255, 255, 255, 1];
    for (const l of layers.reverse()) base = over(l, base);
    return base;
  };
  const out = {};
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const t = n.textContent.trim(); if (!t) continue;
    const el = n.parentElement; const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const s = getComputedStyle(el);
    if (s.visibility === 'hidden' || +s.opacity === 0 || el.closest('.leaflet-tile-pane,.leaflet-control-attribution,[aria-hidden=true]')) continue;
    const bg = bgOf(el); if (!bg) continue;
    const fg = rgba(s.color); let op = 1; for (let e = el; e; e = e.parentElement) op *= +getComputedStyle(e).opacity; fg[3] *= op;
    const f = over(fg, bg);
    const px = parseFloat(s.fontSize), wt = +s.fontWeight; const large = px >= 24 || (px >= 18.66 && wt >= 700);
    const k = hex(f) + hex(bg) + (large ? 'L' : 'N');
    if (!out[k]) out[k] = { label: `${location.pathname} "${t.slice(0, 35)}" ${px}px/${wt}`, foreground: hex(f), background: hex(bg), text_size: large ? 'large' : 'normal' };
  }
  document.querySelectorAll('input:not([type=file])').forEach(i => {
    const bg = bgOf(i); const pbg = bgOf(i.parentElement) || [255, 255, 255, 1]; if (!bg) return;
    out['ph' + i.placeholder] = { label: `${location.pathname} placeholder "${i.placeholder}"`, foreground: hex(over(rgba(getComputedStyle(i, '::placeholder').color), bg)), background: hex(bg), text_size: 'normal' };
    out['bd' + i.placeholder] = { label: `${location.pathname} borde de input "${i.placeholder}"`, foreground: hex(over(rgba(getComputedStyle(i).borderTopColor), pbg)), background: hex(pbg), text_size: 'ui' };
  });
  return Object.values(out);
})();
