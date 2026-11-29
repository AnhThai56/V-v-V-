/* Trang lập thực đơn: thẻ thành viên (ước tính năng lượng tại chỗ, cảnh báo từ chối), thêm/xóa thành viên.
 * Công thức giống engine.py (Mifflin-St Jeor); con số chính thức luôn do máy chủ tính khi lập thực đơn. */
(function () {
  'use strict';
  const form = document.getElementById('plan-form');
  if (!form) return;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const ACTS = {}; try { JSON.parse(form.dataset.acts || '[]').forEach(a => { ACTS[a.id] = a.f; }); } catch (e) { /* bỏ qua */ }
  const ADJ = { normal: 0, lose: -500, gain: 400 };
  const roundHalfUp = x => Math.floor(x + 0.5);
  const SEXN = { nam: 'Nam', nu: 'Nữ' };
  const GOALN = { normal: 'bình thường', lose: 'giảm cân', gain: 'tăng cân' };

  function read(card) {
    const g = k => { const el = $(`[data-f="${k}"]`, card); return el ? (el.type === 'checkbox' ? el.checked : el.value) : ''; };
    return { name: g('name'), sex: g('sex'), age: +g('age'), height: +g('height'), weight: +g('weight'), activity: g('activity'), goal: g('goal'),
      preg: g('preg'), breast: g('breast'), chronic: g('chronic'), severe: g('severe') };
  }
  function kcalOf(m) {
    const bmr = 10 * m.weight + 6.25 * m.height - 5 * m.age + (m.sex === 'nam' ? 5 : -161);
    let k = bmr * (ACTS[m.activity] || 1.375) + (ADJ[m.goal] || 0);
    if (m.goal === 'lose') k = Math.max(k, m.sex === 'nam' ? 1500 : 1200);
    return roundHalfUp(k / 10) * 10;
  }
  function issues(m, i) {
    const who = (m.name || '').trim() || `Người ${i + 1}`, out = [];
    if (m.age < 18 || m.age > 50) out.push(`${who} ${m.age} tuổi, ngoài độ tuổi 18–50 mà dữ liệu hiện hỗ trợ.`);
    if (m.sex === 'nu' && m.preg) out.push(`${who} đang mang thai.`);
    if (m.sex === 'nu' && m.breast) out.push(`${who} đang cho con bú.`);
    if (m.chronic) out.push(`${who} có bệnh mạn tính.`);
    if (m.severe) out.push(`${who} có tiền sử dị ứng nghiêm trọng.`);
    return out;
  }
  function refresh(card) {
    const cards = $$('[data-member]'), i = cards.indexOf(card), m = read(card);
    $('[data-mname]', card).textContent = (m.name || '').trim() || `Người ${i + 1}`;
    $('[data-mkcal]', card).textContent = m.age && m.height && m.weight ? kcalOf(m).toLocaleString('vi-VN') : '–';
    $('[data-msum]', card).textContent = `${SEXN[m.sex] || ''}, ${m.age} tuổi, ${GOALN[m.goal] || ''}`;
    $$('[data-female]', card).forEach(el => { el.hidden = m.sex !== 'nu'; });
    const w = issues(m, i), box = $('[data-mwarn]', card);
    box.replaceChildren();
    if (w.length) {
      // dựng bằng DOM + textContent vì tên thành viên do người dùng gõ
      const p = document.createElement('p'); p.className = 'mem-warn';
      const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), use = document.createElementNS(ns, 'use');
      svg.setAttribute('class', 'i'); use.setAttribute('href', '#i-alert'); svg.appendChild(use);
      const span = document.createElement('span');
      span.textContent = `${w.join(' ')} Hệ thống sẽ từ chối lập thực đơn và khuyên bạn hỏi bác sĩ hoặc chuyên gia dinh dưỡng.`;
      p.append(svg, span); box.appendChild(p);
    }
  }
  const wrap = $('#f-members');
  function all() { $$('[data-member]').forEach(refresh); }
  wrap.addEventListener('input', e => { const c = e.target.closest('[data-member]'); if (c) refresh(c); });
  wrap.addEventListener('change', e => { const c = e.target.closest('[data-member]'); if (c) refresh(c); });
  wrap.addEventListener('click', e => {
    const del = e.target.closest('[data-mdel]'); if (!del) return;
    if ($$('[data-member]').length <= 1) { window.vvToast && window.vvToast('Cần ít nhất 1 thành viên.'); return; }
    del.closest('[data-member]').remove(); all();
  });
  $('#btn-member-add').addEventListener('click', async e => {
    const cards = $$('[data-member]'), max = +form.dataset.maxMembers || 1;
    if (cards.length >= max) { window.vvToast && window.vvToast(`Gói hiện tại tối đa ${max} thành viên. Nâng cấp Premium để thêm.`); return; }
    const next = Math.max(-1, ...cards.map(c => +c.dataset.idx)) + 1;
    const res = await fetch(e.currentTarget.dataset.url + '?i=' + next, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } });
    wrap.insertAdjacentHTML('beforeend', await res.text());
    all();
  });
  all();
})();
