/* Vị và Ví – JS dùng chung. Không thư viện ngoài.
 * Giao diện do Django dựng sẵn (server-rendered); file này chỉ lo các tương tác nhỏ:
 *  - form[data-async] và [data-post]: gửi bằng fetch, thay phần trang đích bằng HTML máy chủ trả về
 *  - [data-dialog]: mở hộp thoại với nội dung tải từ máy chủ
 *  - [data-poll]: hỏi lại máy chủ cho tới khi việc nền của AI xong
 *  - [data-vchart]: vẽ biểu đồ từ JSON (dùng BD_CHART)
 *  - input[data-money]: gõ số tiền có dấu chấm ngăn cách hàng nghìn */
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const cookie = n => (document.cookie.split('; ').find(c => c.startsWith(n + '=')) || '').split('=')[1] || '';
  const vnd = n => Math.round(n).toLocaleString('vi-VN');

  /* ---------- Toast ---------- */
  let toastTimer = 0;
  function toast(msg) {
    const t = $('#toast'); if (!t) return;
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 3200);
  }
  window.vvToast = toast;

  /* ---------- Gửi bất đồng bộ, thay HTML ---------- */
  async function send(url, opts) {
    const res = await fetch(url, Object.assign({ credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch', 'X-CSRFToken': cookie('csrftoken') } }, opts));
    const html = await res.text();
    return { ok: res.ok, status: res.status, html, redirected: res.redirected, url: res.url };
  }
  function swap(target, html) {
    target.innerHTML = html;
    afterSwap(target);
  }
  function selectTab(root, name) {
    $$('[data-tab]', root).forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === name)));
    $$('[data-panel]', root).forEach(p => { p.hidden = p.dataset.panel !== name; });
    if (window.BD_CHART) window.BD_CHART.mount(root);
  }
  function restoreTabs(root) {
    let name = ''; try { name = sessionStorage.getItem('vv:tab') || ''; } catch (err) { /* bỏ qua */ }
    $$('[data-tabs-root]', root).forEach(r => { if (name && $(`[data-tab="${name}"]`, r)) selectTab(r, name); });
  }
  document.addEventListener('submit', e => {
    const b = e.submitter;
    if (b && b.dataset && b.dataset.confirm && !window.confirm(b.dataset.confirm)) e.preventDefault();
  }, true);
  function afterSwap(root) {
    $$('.chat-msgs', root).forEach(m => { m.scrollTop = m.scrollHeight; });
    restoreTabs(root);
    $$('[data-vchart]', root).forEach(drawChart);
    if (window.BD_CHART) window.BD_CHART.mount(root);
    $$('input[data-money]', root).forEach(bindMoney);
    $$('[data-poll]', root).forEach(startPoll);
    root.dispatchEvent(new CustomEvent('vv:swapped', { bubbles: true }));
  }
  window.vvAfterSwap = afterSwap;

  document.addEventListener('submit', async e => {
    const f = e.target.closest('form[data-async]'); if (!f) return;
    e.preventDefault();
    const target = $(f.dataset.target || '#results'); if (!target) return;
    const btn = e.submitter || $('button[type=submit]', f);
    if (btn) btn.disabled = true;
    target.setAttribute('aria-busy', 'true');
    try {
      $$('input[data-money]', f).forEach(i => { i.dataset.shown = i.value; i.value = i.value.replace(/\D/g, ''); });
      const fd = new FormData(f);
      $$('input[data-money]', f).forEach(i => { i.value = i.dataset.shown; });
      const r = await send(f.action || location.href, { method: (f.method || 'post').toUpperCase(), body: fd });
      if (r.redirected && !r.url.startsWith(location.origin + location.pathname)) { location.href = r.url; return; }
      swap(target, r.html);
      if (f.dataset.scroll !== 'no') target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      toast('Không kết nối được máy chủ. Thử lại sau.');
    } finally {
      if (btn) btn.disabled = false;
      target.removeAttribute('aria-busy');
    }
  });

  document.addEventListener('click', async e => {
    const post = e.target.closest('[data-post]');
    if (post) {
      if (post.type !== 'checkbox') e.preventDefault();
      const target = $(post.dataset.target || '#results'); if (!target) return;
      const body = new FormData();
      // data-f-<tên>="giá trị" thành trường form <tên>; data-include="#id" thêm giá trị của một ô nhập
      Object.keys(post.dataset).forEach(k => { if (k.startsWith('f') && k.length > 1 && k[1] === k[1].toUpperCase()) body.append(k.slice(1, 2).toLowerCase() + k.slice(2), post.dataset[k]); });
      const inc = post.dataset.include ? $(post.dataset.include) : null;
      if (inc) body.append(inc.name || 'text', inc.value);
      if (post.type === 'checkbox') body.append('checked', post.checked ? '1' : '0');
      if (post.dataset.confirm && !window.confirm(post.dataset.confirm)) return;
      const dlg = post.closest('dialog');
      if (post.type !== 'checkbox') post.disabled = true;
      try {
        const r = await send(post.dataset.post, { method: 'POST', body });
        if (post.dataset.outer) { const parent = target.parentElement; target.outerHTML = r.html; afterSwap(parent || document); }
        else swap(target, r.html);
        if (inc && post.dataset.clear) inc.value = '';
        if (dlg && dlg.open) dlg.close();
        if (post.dataset.toast) toast(post.dataset.toast);
      } catch (err) { toast('Không kết nối được máy chủ.'); }
      finally { post.disabled = false; }
      return;
    }
    const tab = e.target.closest('[data-tab]');
    if (tab) {
      const root = tab.closest('[data-tabs-root]'); if (!root) return;
      selectTab(root, tab.dataset.tab);
      try { sessionStorage.setItem('vv:tab', tab.dataset.tab); } catch (err) { /* bỏ qua */ }
      return;
    }
    const dlg = e.target.closest('[data-dialog]');
    if (dlg) {
      e.preventDefault();
      const d = $('#dish-dialog'); if (!d) return;
      const r = await send(dlg.dataset.dialog, { method: 'GET' });
      d.innerHTML = r.html; afterSwap(d);
      if (!d.open) d.showModal();
      return;
    }
    if (e.target.closest('[data-close]')) { const d = $('#dish-dialog'); if (d) d.close(); return; }
    const d = $('#dish-dialog');
    if (d && e.target === d) d.close();
  });

  /* ---------- Hỏi lại cho tới khi việc nền xong ---------- */
  function startPoll(el) {
    if (el.dataset.polling) return; el.dataset.polling = '1';
    const ms = +el.dataset.pollMs || 1200;
    const tick = async () => {
      if (!document.body.contains(el)) return;
      try {
        const r = await send(el.dataset.poll, { method: 'GET' });
        const wrap = document.createElement('div'); wrap.innerHTML = r.html;
        const next = wrap.firstElementChild;
        if (next) { el.replaceWith(next); afterSwap(next.parentElement || document); if (next.matches('[data-poll]')) return; return; }
      } catch (err) { /* thử lại ở lần sau */ }
      setTimeout(tick, ms);
    };
    setTimeout(tick, ms);
  }

  /* ---------- Số tiền ---------- */
  function bindMoney(inp) {
    if (inp.dataset.bound) return; inp.dataset.bound = '1';
    const fmt = () => { const d = inp.value.replace(/\D/g, ''); inp.value = d ? vnd(+d) : ''; };
    inp.addEventListener('input', fmt); fmt();
  }
  document.addEventListener('submit', e => { $$('input[data-money]', e.target).forEach(i => { if (!e.target.matches('[data-async]')) i.value = i.value.replace(/\D/g, ''); }); }, true);

  /* ---------- Biểu đồ từ JSON ---------- */
  const FMT = {
    num: v => String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, '.'),
    k: v => (v >= 1000 ? Math.round(v / 1000) + 'k' : String(Math.round(v))),
    vnd: v => vnd(v) + 'đ',
    pct: v => Math.round(v) + '%',
  };
  function drawChart(el) {
    if (el.dataset.drawn || !window.BD_CHART) return;
    let s; try { s = JSON.parse(el.dataset.vchart); } catch (err) { return; }
    el.dataset.drawn = '1';
    const fy = FMT[s.fmtY || 'num'], fx = FMT[s.fmtX || 'num'];
    const tips = s.tips || [];
    let spec;
    if (s.type === 'hbar') {
      el.innerHTML = window.BD_CHART.hbar({ rows: s.rows.map(r => ({ label: r.label, value: r.value, text: r.text, tip: r.tip, color: r.color })), max: s.max, diverging: s.diverging });
      return;
    }
    if (s.type === 'stack') { el.innerHTML = window.BD_CHART.stack(s); return; }
    if (s.type === 'col') {
      spec = { type: 'col', h: s.h, labels: s.labels, values: s.values, target: s.target, targetLabel: s.targetLabel, fmtY: fy,
        tip: i => tips[i] || [s.labels[i], fy(s.values[i])], status: i => (s.over && s.over[i] ? 'over' : ''), label: s.label };
    } else if (s.type === 'line') {
      spec = { type: 'line', h: s.h, labels: s.labels, series: s.series, area: s.area, endLabels: s.endLabels, fmtY: fy,
        tip: i => tips[i] || [s.labels[i]].concat(s.series.map(x => x.name + ': ' + fy(x.values[i]))), label: s.label };
    } else if (s.type === 'scatter') {
      spec = { type: 'scatter', h: s.h, points: s.points.map(p => ({ x: p.x, y: p.y, sel: p.sel, lbl: p.lbl, tip: p.tip || [p.lbl || ''] })), fmtX: fx, fmtY: fy, xLabel: s.xLabel, yLabel: s.yLabel, label: s.label };
    } else return;
    if (s.legend) spec.legend = s.legend;
    el.innerHTML = window.BD_CHART.slot(spec);
    window.BD_CHART.mount(el);
  }

  function init() {
    afterSwap(document);
    window.addEventListener('load', () => { if (window.BD_CHART) window.BD_CHART.mount(document); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
