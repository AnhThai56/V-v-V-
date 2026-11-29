/* Bữa Đủ – biểu đồ SVG/HTML nhẹ, không thư viện ngoài.
 * Biểu đồ SVG đo bề rộng thật của khung rồi mới vẽ (chữ không bị co theo viewBox), vẽ lại khi đổi cỡ cửa sổ.
 * Mọi phần tử có data-tip hiện tooltip khi rê chuột hoặc chạm. Dòng đầu của tooltip in đậm. */
(function (global) {
  'use strict';
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const f1 = v => Math.round(v * 10) / 10;
  const reg = {};
  let seq = 0;

  function niceStep(range, n) {
    const raw = range / n, p = Math.pow(10, Math.floor(Math.log10(raw))), m = raw / p;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
  }
  // Chọn số vạch 3–6 sao cho vạch trên cùng sát giá trị lớn nhất nhất
  function ticks(min, max, n = 4) {
    let best = null;
    for (const k of [n - 1, n, n + 1, n + 2]) {
      if (k < 2) continue;
      const st = niceStep((max - min) || 1, k), a = Math.floor(min / st) * st, b = Math.ceil(max / st) * st;
      if (!best || b < best.b - 1e-9) best = { st, a, b };
    }
    const t = [];
    for (let v = best.a; v <= best.b + best.st / 2; v += best.st) t.push(+v.toFixed(6));
    return t;
  }
  const tipAttr = lines => ` data-tip="${esc(lines.join('\n'))}"`;
  const topRound = (x, y, w, h, r) => {
    r = Math.min(r, w / 2, h);
    return `M${f1(x)} ${f1(y + h)}V${f1(y + r)}Q${f1(x)} ${f1(y)} ${f1(x + r)} ${f1(y)}H${f1(x + w - r)}Q${f1(x + w)} ${f1(y)} ${f1(x + w)} ${f1(y + r)}V${f1(y + h)}Z`;
  };
  const legend = items => `<div class="lg">${items.map(i => `<span><i class="${i.dash ? 'dash' : ''} ${i.dot ? 'dot' : ''}" style="--c:${i.color}"></i>${esc(i.name)}</span>`).join('')}</div>`;

  /* ---------- Cột dọc ---------- */
  function col(s, W) {
    const H = s.h || 200, L = 46, R = 12, T = 14, B = 26, pw = W - L - R, ph = H - T - B, n = s.values.length;
    const top = Math.max(...s.values, s.target || 0) * 1.08, tk = ticks(0, top, 4), ymax = tk[tk.length - 1];
    const y = v => T + ph * (1 - v / ymax), band = pw / n, bw = Math.min(40, band * 0.58);
    const every = band < 44 ? Math.ceil(44 / band) : 1;
    let svg = tk.map(v => `<line x1="${L}" x2="${W - R}" y1="${f1(y(v))}" y2="${f1(y(v))}" class="grid"/><text x="${L - 8}" y="${f1(y(v) + 3.5)}" text-anchor="end">${esc(s.fmtY(v))}</text>`).join('');
    s.values.forEach((v, i) => {
      const x = L + band * i + (band - bw) / 2, hi = s.status ? s.status(i) : '';
      svg += `<g class="hit"${tipAttr(s.tip(i))}><rect x="${f1(L + band * i)}" y="${T}" width="${f1(band)}" height="${ph}" class="hit-r"/>
        <path d="${topRound(x, y(v), bw, Math.max(1, T + ph - y(v)), 4)}" class="mk" style="fill:${hi === 'over' ? 'var(--warn-c)' : 'var(--bar)'}"/></g>`;
      if (i % every === 0) svg += `<text x="${f1(L + band * i + band / 2)}" y="${H - 8}" text-anchor="middle">${esc(s.labels[i])}</text>`;
    });
    svg += `<line x1="${L}" x2="${W - R}" y1="${T + ph}" y2="${T + ph}" class="axis"/>`;
    if (s.target) {
      const ty = f1(y(s.target));
      svg += `<line x1="${L}" x2="${W - R}" y1="${ty}" y2="${ty}" class="ref"/><text x="${W - R}" y="${ty - 5}" text-anchor="end" class="ref-t">${esc(s.targetLabel)}</text>`;
    }
    return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${svg}</svg>`;
  }

  /* ---------- Đường (có đường tham chiếu, crosshair theo từng mốc) ---------- */
  function line(s, W) {
    const H = s.h || 220, L = 50, R = s.endLabels ? 92 : 14, T = 16, B = 26, pw = W - L - R, ph = H - T - B, n = s.labels.length;
    const all = s.series.flatMap(x => x.values), tk = ticks(0, Math.max(...all) * 1.02, 4), ymax = tk[tk.length - 1];
    const x = i => L + (n === 1 ? pw / 2 : pw * i / (n - 1)), y = v => T + ph * (1 - v / ymax);
    const every = pw / n < 46 ? Math.ceil(46 / (pw / n)) : 1;
    let svg = tk.map(v => `<line x1="${L}" x2="${L + pw}" y1="${f1(y(v))}" y2="${f1(y(v))}" class="grid"/><text x="${L - 8}" y="${f1(y(v) + 3.5)}" text-anchor="end">${esc(s.fmtY(v))}</text>`).join('');
    svg += `<line x1="${L}" x2="${L + pw}" y1="${T + ph}" y2="${T + ph}" class="axis"/>`;
    s.labels.forEach((l, i) => { if (i % every === 0 || i === n - 1) svg += `<text x="${f1(x(i))}" y="${H - 8}" text-anchor="middle">${esc(l)}</text>`; });
    if (s.area) {
      const sr = s.series[s.area];
      svg += `<path d="M${f1(x(0))} ${T + ph}${sr.values.map((v, i) => `L${f1(x(i))} ${f1(y(v))}`).join('')}L${f1(x(n - 1))} ${T + ph}Z" style="fill:${sr.color}" opacity=".08"/>`;
    }
    // vùng rê chuột theo mốc
    const bw = n === 1 ? pw : pw / (n - 1);
    s.labels.forEach((l, i) => {
      svg += `<g class="band"${tipAttr(s.tip(i))}><rect x="${f1(Math.max(L, x(i) - bw / 2))}" y="${T}" width="${f1(Math.min(bw, pw))}" height="${ph}" class="hit-r"/><line x1="${f1(x(i))}" x2="${f1(x(i))}" y1="${T}" y2="${T + ph}" class="xh"/></g>`;
    });
    s.series.forEach(sr => {
      const d = sr.values.map((v, i) => `${i ? 'L' : 'M'}${f1(x(i))} ${f1(y(v))}`).join('');
      svg += `<path d="${d}" fill="none" style="stroke:${sr.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"${sr.dash ? ' stroke-dasharray="5 4"' : ''} pointer-events="none"/>`;
      if (sr.markers) svg += sr.values.map((v, i) => `<circle cx="${f1(x(i))}" cy="${f1(y(v))}" r="4" style="fill:${sr.color}" class="ring" pointer-events="none"/>`).join('');
      if (s.endLabels) {
        const v = sr.values[n - 1];
        svg += `<text x="${f1(x(n - 1) + 8)}" y="${f1(y(v) + (sr.labelDy || 0) + 3.5)}" class="end-t">${esc(sr.endLabel)}</text>`;
      }
    });
    return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${svg}</svg>`;
  }

  /* ---------- Phân tán ---------- */
  function scatter(s, W) {
    const H = s.h || 280, L = 46, R = 16, T = 14, B = 40, pw = W - L - R, ph = H - T - B;
    const xs = s.points.map(p => p.x), ys = s.points.map(p => p.y);
    const tx = ticks(0, Math.max(...xs) * 1.05, W < 420 ? 3 : 5), ty = ticks(0, Math.max(...ys) * 1.08, 4);
    const xmax = tx[tx.length - 1], ymax = ty[ty.length - 1];
    const X = v => L + pw * v / xmax, Y = v => T + ph * (1 - v / ymax);
    let svg = ty.map(v => `<line x1="${L}" x2="${L + pw}" y1="${f1(Y(v))}" y2="${f1(Y(v))}" class="grid"/><text x="${L - 8}" y="${f1(Y(v) + 3.5)}" text-anchor="end">${esc(s.fmtY(v))}</text>`).join('');
    svg += tx.map(v => `<text x="${f1(X(v))}" y="${T + ph + 16}" text-anchor="middle">${esc(s.fmtX(v))}</text>`).join('');
    svg += `<line x1="${L}" x2="${L + pw}" y1="${T + ph}" y2="${T + ph}" class="axis"/><line x1="${L}" x2="${L}" y1="${T}" y2="${T + ph}" class="axis"/>`;
    svg += `<text x="${L + pw}" y="${H - 4}" text-anchor="end" class="ax-t">${esc(s.xLabel)}</text><text x="${L + 4}" y="${T + 10}" class="ax-t">${esc(s.yLabel)}</text>`;
    const order = [...s.points].sort((a, b) => (a.sel ? 1 : 0) - (b.sel ? 1 : 0));
    order.forEach(p => {
      svg += `<g class="hit pt"${tipAttr(p.tip)}${p.open ? ` data-open="${esc(p.open)}"` : ''}><circle cx="${f1(X(p.x))}" cy="${f1(Y(p.y))}" r="10" class="hit-r"/>
        <circle cx="${f1(X(p.x))}" cy="${f1(Y(p.y))}" r="${p.sel ? 5 : 4}" class="${p.sel ? 'ring mk' : 'mk'}" style="fill:${p.sel ? 'var(--brand)' : 'var(--dot)'}"/></g>`;
    });
    // nhãn trực tiếp cho vài điểm được chọn, tránh chồng chữ
    const placed = [];
    s.points.filter(p => p.lbl).slice(0, W < 480 ? 2 : 3).forEach(p => {
      const px = X(p.x), py = Y(p.y), tw = p.lbl.length * 6.2, right = px + 9 + tw < L + pw;
      const x0 = right ? px + 9 : px - 9 - tw;
      let ly = py + 3.5;
      while (placed.some(q => Math.abs(q.y - ly) < 13 && x0 < q.x1 && x0 + tw > q.x0)) ly -= 13;
      placed.push({ x0, x1: x0 + tw, y: ly });
      svg += `<text x="${f1(right ? px + 9 : px - 9)}" y="${f1(ly)}" text-anchor="${right ? 'start' : 'end'}" class="pt-t">${esc(p.lbl)}</text>`;
    });
    return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${svg}</svg>`;
  }

  const RENDER = { col, line, scatter };
  function slot(spec) {
    const id = 'c' + (++seq);
    reg[id] = spec;
    return `${spec.legend ? legend(spec.legend) : ''}<div class="vchart" data-chart="${id}" role="img" aria-label="${esc(spec.label || '')}" style="height:${spec.h || 200}px"></div>`;
  }
  function mount(root) {
    (root || document).querySelectorAll('[data-chart]').forEach(el => {
      const s = reg[el.dataset.chart], w = Math.floor(el.clientWidth);
      if (!s || !w || String(w) === el.dataset.w) return;
      el.dataset.w = w;
      el.innerHTML = RENDER[s.type](s, w);
    });
    Object.keys(reg).forEach(id => { if (!document.querySelector(`[data-chart="${id}"]`)) delete reg[id]; });
  }

  /* ---------- Thanh ngang (HTML) ----------
   * rows: [{label, value, text, tip, color, icon}] · diverging: thanh lệch hai phía từ mốc 0 */
  function hbar(spec) {
    const mx = spec.max || Math.max(...spec.rows.map(r => Math.abs(r.value)), 1);
    return `<div class="hbars${spec.diverging ? ' div' : ''}" role="list">${spec.rows.map(r => {
      const w = Math.min(1, Math.abs(r.value) / mx) * (spec.diverging ? 50 : 100);
      const left = spec.diverging ? (r.value < 0 ? 50 - w : 50) : 0;
      return `<div class="hb" role="listitem"${r.tip ? tipAttr(r.tip) : ''}>${r.icon || ''}<span class="hb-l">${r.label}</span>
        <span class="hb-t">${spec.diverging ? '<em></em>' : ''}<i style="left:${f1(left)}%;width:${f1(Math.max(w, r.value ? 0.6 : 0))}%;--c:${r.color || 'var(--bar)'}"></i>${spec.marks ? spec.marks.map(m => `<b style="left:${f1(m / mx * 100)}%"></b>`).join('') : ''}</span>
        <span class="hb-v">${r.text}</span></div>`;
    }).join('')}</div>`;
  }

  /* ---------- Thanh xếp chồng 100% (HTML) ---------- */
  function stack(spec) {
    return legend(spec.keys.map(k => ({ name: k.name, color: k.color }))) + `<div class="stk">${spec.rows.map(r => {
      const tot = r.values.reduce((a, b) => a + b, 0) || 1;
      return `<div class="stk-r"><span class="stk-l">${r.label}</span><span class="stk-b">${r.values.map((v, i) => {
        const p = v / tot * 100;
        return `<i style="width:${f1(p)}%;--c:${spec.keys[i].color}"${tipAttr([r.tipHead || r.label, `${spec.keys[i].name}: ${Math.round(p)}%`])}>${p >= 13 ? Math.round(p) + '%' : ''}</i>`;
      }).join('')}</span></div>`;
    }).join('')}</div>`;
  }

  /* ---------- Tooltip dùng chung ---------- */
  let tipEl = null, cur = null;
  function showTip(t, ev) {
    if (!tipEl) { tipEl = document.createElement('div'); tipEl.className = 'ctip'; tipEl.setAttribute('role', 'tooltip'); document.body.appendChild(tipEl); }
    const lines = t.getAttribute('data-tip').split('\n');
    tipEl.innerHTML = `<b>${esc(lines[0])}</b>${lines.slice(1).map(l => `<span>${esc(l)}</span>`).join('')}`;
    tipEl.classList.add('on');
    cur = t;
    place(ev);
  }
  function place(ev) {
    if (!tipEl) return;
    const r = tipEl.getBoundingClientRect(), vw = document.documentElement.clientWidth;
    let x = ev.clientX + 14, y = ev.clientY + 14;
    if (x + r.width > vw - 8) x = ev.clientX - r.width - 14;
    if (y + r.height > window.innerHeight - 8) y = ev.clientY - r.height - 14;
    tipEl.style.transform = `translate(${Math.max(8, x)}px, ${Math.max(8, y)}px)`;
  }
  function hideTip() { if (tipEl) tipEl.classList.remove('on'); cur = null; }
  document.addEventListener('pointerover', e => { const t = e.target.closest && e.target.closest('[data-tip]'); if (t) showTip(t, e); else if (cur) hideTip(); });
  document.addEventListener('pointermove', e => { if (cur) place(e); });
  document.addEventListener('pointerdown', e => { const t = e.target.closest && e.target.closest('[data-tip]'); if (t && e.pointerType !== 'mouse') showTip(t, e); else if (!t) hideTip(); });
  document.addEventListener('scroll', hideTip, { passive: true, capture: true });

  let rz = 0;
  window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => mount(document), 120); });

  global.BD_CHART = { slot, mount, hbar, stack, legend, ticks };
})(window);
