/* Bữa Đủ – ảnh món ăn và nguyên liệu: ảnh chụp từ Wikimedia Commons nếu có, nếu không thì hình vẽ SVG (nhìn từ trên xuống).
 * Mỗi ảnh là một tài liệu SVG riêng, dùng qua <img src="data:image/svg+xml,...">, nên id gradient không đụng nhau.
 * Ảnh sinh ổn định theo id món: cùng món luôn ra cùng một hình. */
(function (global) {
  'use strict';
  const D = global.BD_DATA;
  const f1 = v => Math.round(v * 10) / 10;
  const SHADOW = 'rgba(70,48,26,.16)';

  function rng(seed) {
    let a = (Math.floor(D.hash01(seed) * 1e9) ^ Math.floor(D.hash01(seed + '#') * 1e9)) >>> 0 || 7;
    return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  }
  function hex(c) { const n = parseInt(c.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
  function mix(a, b, t) { const x = hex(a), y = hex(b); return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join(''); }
  const g = (x, y, r, s, body) => `<g transform="translate(${f1(x)} ${f1(y)})${r ? ` rotate(${Math.round(r)})` : ''}${s && s !== 1 ? ` scale(${Math.round(s * 100) / 100})` : ''}">${body}</g>`;

  function blob(r, rnd, n = 9, j = 0.07) {
    const p = [];
    for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2, rr = r * (1 + (rnd() - 0.5) * 2 * j); p.push([Math.cos(a) * rr, Math.sin(a) * rr]); }
    let d = '';
    for (let i = 0; i < n; i++) {
      const a = p[i], b = p[(i + 1) % n];
      if (i === 0) { const z = p[n - 1]; d += `M${f1((z[0] + a[0]) / 2)} ${f1((z[1] + a[1]) / 2)}`; }
      d += `Q${f1(a[0])} ${f1(a[1])} ${f1((a[0] + b[0]) / 2)} ${f1((a[1] + b[1]) / 2)}`;
    }
    return d + 'Z';
  }
  function spots(n, rf, rnd, cx = 60, cy = 60) {
    const out = [], off = rnd() * 6.283;
    for (let i = 0; i < n; i++) {
      const a = off + i * 2.39996 + (rnd() - 0.5) * 0.5;
      const r = rf * Math.sqrt((i + 0.5) / n) * (0.88 + rnd() * 0.16);
      out.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
    }
    return out;
  }

  /* ---------- Miếng thức ăn (vẽ quanh gốc 0,0) ---------- */
  const fish = (L, body, belly, mark, fin) => {
    const h = L * 0.24;
    return `<path d="M${-L / 2} 0 Q${f1(-L * 0.18)} ${f1(-h * 1.25)} ${f1(L * 0.3)} ${f1(-h * 0.35)} L${f1(L / 2)} ${f1(-h * 0.95)} L${f1(L * 0.43)} 0 L${f1(L / 2)} ${f1(h * 0.95)} L${f1(L * 0.3)} ${f1(h * 0.35)} Q${f1(-L * 0.18)} ${f1(h * 1.25)} ${-L / 2} 0Z" fill="${body}"/>
      <path d="M${f1(-L * 0.44)} ${f1(h * 0.12)} Q${f1(-L * 0.1)} ${f1(h * 0.95)} ${f1(L * 0.28)} ${f1(h * 0.3)}" fill="none" stroke="${belly}" stroke-width="${f1(h * 0.5)}" stroke-linecap="round" opacity=".75"/>
      <path d="M${f1(-L * 0.12)} ${f1(-h * 0.85)} Q${f1(L * 0.02)} ${f1(-h * 1.5)} ${f1(L * 0.14)} ${f1(-h * 0.7)}Z" fill="${fin}"/>
      ${[-0.12, 0.02, 0.16].map(t => `<path d="M${f1(L * t)} ${f1(-h * 0.7)} q${f1(L * 0.05)} ${f1(h * 0.7)} 0 ${f1(h * 1.4)}" fill="none" stroke="${mark}" stroke-width="${f1(L * 0.018)}" stroke-linecap="round" opacity=".75"/>`).join('')}
      <circle cx="${f1(-L * 0.35)}" cy="${f1(-h * 0.12)}" r="${f1(L * 0.035)}" fill="#F3EEE4"/><circle cx="${f1(-L * 0.35)}" cy="${f1(-h * 0.12)}" r="${f1(L * 0.02)}" fill="#1E1B18"/>`;
  };
  const tofu = (a, b, c) => `<rect x="-5" y="-5" width="10" height="10" rx="1.8" fill="${a}"/><rect x="-4" y="-4" width="8" height="8" rx="1.4" fill="${b}"/><rect x="-3.2" y="-3.4" width="4" height="1.5" rx=".75" fill="${c}" opacity=".85"/>`;
  const bottle = (liq, cap, label) => `<ellipse cx="25" cy="44" rx="10" ry="2" fill="${SHADOW}"/><rect x="18" y="8" width="12" height="5" rx="1.2" fill="${cap}"/><path d="M20.5 13h7v4.5l3.5 4V42a2 2 0 0 1-2 2H19a2 2 0 0 1-2-2V21.5l3.5-4Z" fill="${liq}"/><rect x="17" y="27" width="14" height="9" fill="${label}"/><rect x="18.6" y="22" width="2" height="18" rx="1" fill="#fff" opacity=".28"/>`;
  const smallBowl = (fill, grains) => `<ellipse cx="24" cy="40" rx="15" ry="3" fill="${SHADOW}"/><path d="M8 25h32a16 14 0 0 1-32 0Z" fill="#E9E3D8"/><path d="M8 25h32a16 14 0 0 1-32 0Z" fill="none" stroke="#D2C9BA" stroke-width=".8"/><ellipse cx="24" cy="25" rx="16" ry="5" fill="${fill}"/>${grains}`;

  const P = {
    /* thịt */
    porkBellyK: () => `<rect x="-6.5" y="-5" width="13" height="10" rx="2.4" fill="#7A3414"/><rect x="-6.5" y="-2.2" width="13" height="2" fill="#C98B4F"/><rect x="-6.5" y="1.7" width="13" height="1.4" fill="#B77842"/><rect x="-5" y="-4.1" width="6" height="1" rx=".5" fill="#fff" opacity=".25"/>`,
    porkSlice: () => `<rect x="-8.5" y="-3.6" width="17" height="7.2" rx="3" fill="#F6EADC"/><rect x="-8.5" y="-1.4" width="17" height="5" rx="2.4" fill="#DCA68D"/><path d="M-6.5 1.1h13" stroke="#C78A72" stroke-width=".7" opacity=".8"/>`,
    porkStir: () => `<path d="M-6 -2 Q-2 -4.6 4 -3 Q7.5 -1 6.5 2 Q2 4.4 -4 3 Q-7.5 1 -6 -2Z" fill="#B46E40"/><path d="M-3.6 -.8 Q0 -2.6 3.6 -1.2" stroke="#D2925E" stroke-width="1" fill="none"/>`,
    crumbleK: () => `<path d="M-2 -1.5Q0 -2.7 2.1 -1.2Q2.9 .7 1 2.1Q-1.3 2.7 -2.5 .8Z" fill="#7C401E"/>`,
    crumbleP: () => `<path d="M-2 -1.5Q0 -2.7 2.1 -1.2Q2.9 .7 1 2.1Q-1.3 2.7 -2.5 .8Z" fill="#B98670"/>`,
    rib: () => `<rect x="-8" y="-4" width="15" height="8" rx="3.6" fill="#87391A"/><rect x="-6" y="-2.6" width="8.5" height="2" rx="1" fill="#B2642E" opacity=".85"/><circle cx="7" cy="0" r="2.3" fill="#EFE2C9" stroke="#D2BF9E" stroke-width=".5"/>`,
    chicken: () => `<path d="M-6 -3Q-4 -7 2 -6Q7 -5 7 0Q7 5 1 6Q-6 6 -7 1Q-7 -1 -6 -3Z" fill="#C8873A"/><ellipse cx="-1" cy="-2" rx="3.2" ry="1.6" fill="#E3AC62" opacity=".85"/>`,
    chickenK: () => `<path d="M-6 -3Q-4 -7 2 -6Q7 -5 7 0Q7 5 1 6Q-6 6 -7 1Q-7 -1 -6 -3Z" fill="#B0652C"/><ellipse cx="-1" cy="-2" rx="3.2" ry="1.6" fill="#D38B48" opacity=".9"/>`,
    chickenSlice: () => `<rect x="-9" y="-3.6" width="18" height="7.2" rx="2.4" fill="#F3E0C3"/><rect x="-9" y="-3.6" width="18" height="7.2" rx="2.4" fill="none" stroke="#C68840" stroke-width="1.5"/><path d="M-4 -3.6l2 7.2M1 -3.6l2 7.2" stroke="#D9A866" stroke-width=".6" opacity=".6"/>`,
    chickenShred: () => `<path d="M-6 0Q-3 -2 0 0T6 0" stroke="#F2DFC3" stroke-width="2.4" fill="none" stroke-linecap="round"/><path d="M-6 0Q-3 -2 0 0T6 0" stroke="#E0C49E" stroke-width=".6" fill="none" stroke-linecap="round"/>`,
    beef: () => `<path d="M-7 -2Q-2 -5 4 -3Q8 -1 7 2Q2 5 -4 3Q-8 1 -7 -2Z" fill="#76382A"/><path d="M-4 -1Q0 -3 4 -1.5" stroke="#9C5440" stroke-width="1" fill="none"/>`,
    fillet: () => `<rect x="-9" y="-6" width="18" height="12" rx="4" fill="#B0612A"/><path d="M-7 -2Q0 -4 7 -2" stroke="#D9975A" stroke-width="1.2" fill="none"/><path d="M-7 2Q0 0 7 2" stroke="#D9975A" stroke-width="1" fill="none" opacity=".7"/>`,
    fishFried: () => fish(54, '#C27F2F', '#E2AC5A', '#8A5016', '#A9681F'),
    fishK: () => fish(40, '#7E4A2C', '#A96C43', '#5A3018', '#6A3B20'),
    shrimp: () => `<path d="M4 -4.5A5.5 5.5 0 1 0 4.8 4" fill="none" stroke="#DF6430" stroke-width="4.4" stroke-linecap="round"/><path d="M4 -4.5A5.5 5.5 0 1 0 4.8 4" fill="none" stroke="#F4A46A" stroke-width="1.4" stroke-dasharray="1.1 1.9"/><path d="M4.6 3.6L8.4 6.6L8 2.4Z" fill="#C24E1E"/>`,
    squid: () => `<rect x="-6" y="-4" width="12" height="8" rx="3" fill="#F4E9DA"/><path d="M-4 -3L2 3M-1 -3.6L4.5 2M-5 0L-1 4M-4 3L2 -3M0 3.6L4.5 -1" stroke="#E2C6A4" stroke-width=".6"/><rect x="-6" y="-4" width="12" height="8" rx="3" fill="none" stroke="#E7A486" stroke-width=".8" opacity=".7"/>`,
    eggHalfK: () => `<ellipse rx="7" ry="6" fill="#B9763C"/><ellipse rx="6" ry="5" fill="#D39657"/><circle cx=".5" cy=".3" r="3.4" fill="#EFA23A"/><circle cx="-.3" cy="-.4" r="1.4" fill="#F7C766"/>`,
    friedEgg: () => `<path d="M-11 -2Q-10 -10 -1 -9Q8 -10 10 -2Q12 6 3 9Q-6 11 -10 5Q-12 2 -11 -2Z" fill="#FFFCF4" stroke="#E5C189" stroke-width="1.2"/><circle cx="1" cy="0" r="4.6" fill="#F4A21F"/><circle cx="-.4" cy="-1.4" r="1.4" fill="#FBD47E"/>`,
    eggRoll: () => `<circle r="6.2" fill="#F2C64B" stroke="#D99F30" stroke-width="1"/><path d="M0 0m-1 0a1 1 0 1 1 2 0a2 2 0 1 1 -4 0a3 3 0 1 1 6 0a4 4 0 1 1 -8 0" fill="none" stroke="#DFA537" stroke-width=".75"/><circle cx="2.4" cy="-2.6" r=".8" fill="#E9782A"/><circle cx="-2.8" cy="2.2" r=".7" fill="#5AA145"/><circle cx="3" cy="2.6" r=".7" fill="#5AA145"/>`,
    eggRibbon: () => `<path d="M-6 0Q-3 -2.6 0 0T6 0" stroke="#F3CE57" stroke-width="2.4" fill="none" stroke-linecap="round" opacity=".95"/>`,
    scramble: () => `<path d="M-1.8 -1.2Q0 -2.4 1.9 -1Q2.6 .6 .9 1.9Q-1.2 2.4 -2.2 .7Z" fill="#F1C346"/>`,
    tofuF: () => tofu('#D39338', '#E8B65C', '#F6D58C'),
    tofuK: () => tofu('#8E5020', '#B06C30', '#CF9050'),
    tofuW: () => tofu('#E5DAC3', '#F7F1E4', '#FFFFFF'),
    tofuStuffed: () => tofu('#D39338', '#E8B65C', '#F6D58C') + '<circle r="2.7" fill="#99573A"/><circle cx="-.6" cy="-.6" r="1" fill="#B8714E"/>',
    tofuStrip: () => `<rect x="-5.5" y="-1.6" width="11" height="3.2" rx="1" fill="#E0A851"/>`,
    /* rau củ */
    mgStem: () => `<path d="M-12 0Q0 -2.4 12 0" stroke="#5F9A38" stroke-width="2.3" fill="none" stroke-linecap="round"/><path d="M-12 0Q0 -2.4 12 0" stroke="#9CCA70" stroke-width=".7" fill="none" opacity=".85"/>`,
    mgLeaf: () => `<path d="M0 0Q4 -3.4 12 0Q4 3.4 0 0Z" fill="#33722A"/><path d="M0 0L10 0" stroke="#5E9C45" stroke-width=".5"/>`,
    mgStemB: () => `<path d="M-12 0Q0 -2.4 12 0" stroke="#6DAE3E" stroke-width="2.3" fill="none" stroke-linecap="round"/><path d="M-12 0Q0 -2.4 12 0" stroke="#B4DB86" stroke-width=".7" fill="none"/>`,
    mgLeafB: () => `<path d="M0 0Q4 -3.4 12 0Q4 3.4 0 0Z" fill="#428C30"/><path d="M0 0L10 0" stroke="#74B356" stroke-width=".5"/>`,
    bokchoy: () => `<path d="M-12 0L-3 0" stroke="#CFE4A1" stroke-width="3.4" stroke-linecap="round"/><path d="M-4 0Q0 -7 8 -3.4Q11 0 8 3.4Q0 7 -4 0Z" fill="#3A8433"/><path d="M-3 0Q2 -.6 8 0" stroke="#78B762" stroke-width=".7" fill="none"/>`,
    napa: () => `<path d="M-9 -4Q0 -8.5 9 -4Q11 0 9 4Q0 8.5 -9 4Q-11 0 -9 -4Z" fill="#DCE8B0"/><path d="M-9 0L9 0" stroke="#F6F7EA" stroke-width="3.6" stroke-linecap="round"/><path d="M-6 -5Q0 -7.5 6 -5" stroke="#B9D27F" stroke-width="1" fill="none"/>`,
    cabbage: () => `<path d="M-7 -5L5 -6L8 1L2 6L-7 4Z" fill="#CDE1A2" stroke="#B2CC7F" stroke-width=".8" stroke-linejoin="round"/><path d="M-5 -3Q0 0 6 -2M-4 2Q1 2 5 3" stroke="#B2CC7F" stroke-width=".7" fill="none"/>`,
    smallLeaf: () => `<ellipse rx="3" ry="1.7" fill="#3F8634"/><path d="M-2.4 0H2.4" stroke="#6CAA55" stroke-width=".4"/>`,
    floret: () => `<rect x="-1.4" y="1" width="2.8" height="6.4" rx="1.2" fill="#A3C870"/><circle cx="-3" cy="-1" r="3.3" fill="#2E6C2A"/><circle cx="3" cy="-1" r="3.3" fill="#2E6C2A"/><circle cx="0" cy="-3.6" r="3.4" fill="#357530"/><circle cx="-1.6" cy="1.4" r="2.8" fill="#2E6C2A"/><circle cx="2" cy="1.3" r="2.8" fill="#357530"/><circle cx="-1" cy="-4.4" r="1.1" fill="#4F9140"/><circle cx="3.2" cy="-1.8" r="1" fill="#4F9140"/>`,
    bean: () => `<rect x="-9" y="-1.6" width="18" height="3.2" rx="1.6" fill="#5A9A37"/><path d="M-7 -.4H7" stroke="#88BF5F" stroke-width=".8" stroke-linecap="round"/>`,
    beanDice: () => `<rect x="-1.5" y="-1.2" width="3" height="2.4" rx=".6" fill="#5A9A37"/>`,
    sprout: () => `<path d="M-7 1Q0 -2 7 0" stroke="#F3EFD8" stroke-width="1.6" fill="none" stroke-linecap="round"/><path d="M-7 1Q0 -2 7 0" stroke="#D6D0B0" stroke-width=".4" fill="none"/><ellipse cx="7.4" cy="0" rx="1.7" ry="1.2" fill="#E2D27C"/>`,
    pumpkin: () => `<rect x="-4.5" y="-4.5" width="9" height="9" rx="2" fill="#E38824"/><rect x="-3.4" y="-3.7" width="5" height="2.3" rx="1" fill="#F3AE55" opacity=".9"/><rect x="-4.5" y="2.6" width="9" height="1.9" rx=".9" fill="#7E8B40"/>`,
    gourd: () => `<path d="M-6 -4H6Q7 0 6 4H-6Q-7 0 -6 -4Z" fill="#DAE9BE" opacity=".95"/><path d="M-6 -4H6" stroke="#6C9A49" stroke-width="1.4" stroke-linecap="round"/><path d="M-3 0H3" stroke="#EEF5DE" stroke-width="1.2" stroke-linecap="round"/>`,
    loofah: () => `<circle r="5" fill="#D2E4A9" stroke="#86AD58" stroke-width="1"/>${[0, 72, 144, 216, 288].map(a => `<circle cx="${f1(Math.cos(a * Math.PI / 180) * 2.2)}" cy="${f1(Math.sin(a * Math.PI / 180) * 2.2)}" r=".6" fill="#F0F5DC"/>`).join('')}`,
    stripG: () => `<rect x="-7" y="-1.1" width="14" height="2.2" rx="1.1" fill="#C8E09A"/>`,
    stripO: () => `<rect x="-6.5" y="-1" width="13" height="2" rx="1" fill="#EC8434"/>`,
    carrot: () => `<circle r="3.6" fill="#EC7C2B"/><circle r="2.1" fill="none" stroke="#F6AA68" stroke-width=".8"/>`,
    carrotDice: () => `<rect x="-1.5" y="-1.5" width="3" height="3" rx=".6" fill="#EC7C2B"/>`,
    potato: () => `<rect x="-4.6" y="-4.6" width="9.2" height="9.2" rx="2.2" fill="#E8C97B"/><rect x="-3.4" y="-3.6" width="5" height="2.2" rx="1" fill="#F4DEA2"/>`,
    tomato: () => `<path d="M-6 3Q0 -7 6 3Q0 5 -6 3Z" fill="#D63E29"/><path d="M-4 2.2Q0 -4 4 2.2Q0 3.4 -4 2.2Z" fill="#E86848"/><circle cx="-1.5" cy="1" r=".6" fill="#F4C66A"/><circle cx="1.5" cy="1" r=".6" fill="#F4C66A"/>`,
    tomatoSlice: () => `<circle r="6" fill="#D63F2A"/><circle r="4.7" fill="#E8664A"/>${[45, 135, 225, 315].map(a => `<ellipse cx="${f1(Math.cos(a * Math.PI / 180) * 2.4)}" cy="${f1(Math.sin(a * Math.PI / 180) * 2.4)}" rx="1.4" ry=".8" transform="rotate(${a} ${f1(Math.cos(a * Math.PI / 180) * 2.4)} ${f1(Math.sin(a * Math.PI / 180) * 2.4)})" fill="#F2B95E"/>`).join('')}<circle r="1" fill="#F08F6E"/>`,
    cucumber: () => `<circle r="5.2" fill="#4A8737"/><circle r="4.3" fill="#E1EEC4"/>${[0, 60, 120, 180, 240, 300].map(a => `<ellipse cx="${f1(Math.cos(a * Math.PI / 180) * 1.9)}" cy="${f1(Math.sin(a * Math.PI / 180) * 1.9)}" rx=".7" ry=".4" fill="#C7DA9B"/>`).join('')}`,
    cucumberStrip: () => `<rect x="-6" y="-1.2" width="12" height="2.4" rx="1" fill="#DDEBBE"/><rect x="-6" y="-1.2" width="12" height=".9" rx=".45" fill="#4A8737"/>`,
    mushroom: () => `<path d="M-5 0Q-5 -6 0 -6Q5 -6 5 0Q5 5 0 5.5Q-5 5 -5 0Z" fill="#E3D6C3"/><path d="M-5 -.5Q-5 -6 0 -6Q5 -6 5 -.5Q0 -2.2 -5 -.5Z" fill="#6A594C"/>`,
    sweetPotato: () => `<ellipse rx="9" ry="6" fill="#86395F"/><ellipse rx="7.6" ry="4.8" fill="#EFB247"/><ellipse cx="-2" cy="-1.5" rx="3" ry="1.4" fill="#F7CF7C" opacity=".8"/>`,
    /* tinh bột, trái cây, sữa */
    baguette: () => `<rect x="-22" y="-8" width="44" height="16" rx="8" fill="#CF8C3E"/><rect x="-20" y="-7" width="40" height="9" rx="4.5" fill="#E2A858"/>${[-12, -2, 8].map(x => `<ellipse cx="${x}" cy="-1.5" rx="5" ry="1.6" transform="rotate(-25 ${x} -1.5)" fill="#F2D49A"/>`).join('')}`,
    banana: () => `<path d="M-14 -4Q-2 10 14 -6Q15 -7 14.6 -4Q2 14 -13 -1Z" fill="#F1C943" stroke="#D2A42A" stroke-width=".8"/><circle cx="14.2" cy="-5.6" r="1" fill="#6B4E2A"/><path d="M-14 -4L-15.6 -5.2" stroke="#6B4E2A" stroke-width="1.4" stroke-linecap="round"/>`,
    bananaSlice: () => `<circle r="3.6" fill="#F6EBC6" stroke="#E6D196" stroke-width=".6"/><circle r=".9" fill="#D7C188"/>`,
    orangeHalf: () => `<circle r="12" fill="#EC8822"/><circle r="10.6" fill="#F9DAA2"/><circle r="9.6" fill="#F5A13A"/>${[0, 45, 90, 135, 180, 225, 270, 315].map(a => `<path d="M0 0L${f1(Math.cos(a * Math.PI / 180) * 9.6)} ${f1(Math.sin(a * Math.PI / 180) * 9.6)}" stroke="#FBD9A2" stroke-width=".8"/>`).join('')}<circle r="1.2" fill="#FBE3B8"/>`,
    papaya: () => `<path d="M-12 4Q0 -10 12 4Q0 8 -12 4Z" fill="#EF8A3D"/><path d="M-12 4Q0 8 12 4" stroke="#7FA347" stroke-width="1.6" fill="none"/><path d="M-7 1Q0 -6 7 1" stroke="#F7B072" stroke-width="1" fill="none"/>`,
    watermelon: () => `<path d="M0 -11L10 6Q0 10 -10 6Z" fill="#E64657"/><path d="M10 6Q0 10 -10 6" stroke="#EDF2D4" stroke-width="2.4" fill="none"/><path d="M10.9 7.3Q0 11.7 -10.9 7.3" stroke="#4B8A39" stroke-width="1.8" fill="none"/>${[[-2, -2], [2, 0], [-3.5, 3], [1, 4], [4.5, 3.6], [0, -5]].map(([x, y]) => `<ellipse cx="${x}" cy="${y}" rx=".6" ry=".95" fill="#2A2420"/>`).join('')}`,
    peanut: () => `<ellipse rx="2.8" ry="1.9" fill="#CE945A"/><path d="M0 -1.8V1.8" stroke="#B37A44" stroke-width=".5"/><ellipse cx="-1.1" cy="-.6" rx=".9" ry=".5" fill="#E3B27A"/>`,
    cashew: () => `<path d="M-3.6 -.6Q-3.8 -4 0 -4.1Q3.8 -4 3.8 0Q3.8 3.8 .6 3.9Q-1 3.9 -1.1 2.6Q-1.1 1.3 .4 1.1Q1.5 .9 1.5 -.4Q1.4 -1.9 0 -2Q-1.6 -2 -1.7 -.5Z" fill="#E5C990"/><path d="M-2.6 -1.2Q-2.2 -3.2 0 -3.3" stroke="#F3DFB4" stroke-width=".6" fill="none"/>`,
    /* rắc */
    garlic: () => `<circle r=".95" fill="#E5B355"/>`,
    scallion: () => `<circle r="1.3" fill="none" stroke="#5AA145" stroke-width=".95"/>`,
    pepper: () => `<circle r=".45" fill="#2E2621"/>`,
    lemongrass: () => `<rect x="-1.2" y="-.6" width="2.4" height="1.2" rx=".4" fill="#E4D893"/>`,
    ginger: () => `<rect x="-3" y="-.5" width="6" height="1" rx=".5" fill="#E7C46A"/>`,
    chili: () => `<circle r="1.5" fill="#D6352A"/><circle r=".7" fill="#F2C27A"/>`,
    sesame: () => `<ellipse rx=".8" ry=".45" fill="#2C2622"/>`,
    sesameW: () => `<ellipse rx=".8" ry=".45" fill="#F4ECD9"/>`,
    oat: () => `<ellipse rx="2.2" ry="1.4" fill="#D9BE88"/><ellipse cx="-.5" cy="-.4" rx="1" ry=".5" fill="#EAD5A8"/>`,
    mungBit: () => `<circle r="1" fill="#C9B54E"/>`
  };

  /* ---------- Vật đựng ---------- */
  const liquidDefs = c => `<radialGradient id="lq" cx=".42" cy=".38" r=".75"><stop offset="0" stop-color="${mix(c, '#ffffff', 0.22)}"/><stop offset="1" stop-color="${mix(c, '#000000', 0.12)}"/></radialGradient>`;
  function plate(R) {
    return `<circle cx="62.5" cy="63.5" r="${R}" fill="${SHADOW}"/><circle cx="60" cy="60" r="${R}" fill="#FBFAF7" stroke="#E2DCD1" stroke-width=".8"/>
      <circle cx="60" cy="60" r="${f1(R * 0.75)}" fill="#F3EFE8"/><circle cx="60" cy="60" r="${f1(R * 0.75)}" fill="none" stroke="#E7E1D7" stroke-width=".8"/>
      <path d="M${f1(60 - R * 0.85)} ${f1(60 - R * 0.31)}A${f1(R * 0.9)} ${f1(R * 0.9)} 0 0 1 ${f1(60 - R * 0.31)} ${f1(60 - R * 0.85)}" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>`;
  }
  function bowl(R, inner, fill) {
    return `<circle cx="62.5" cy="64" r="${R}" fill="${SHADOW}"/><circle cx="60" cy="60" r="${R}" fill="#F7F4EF" stroke="#D8D0C3" stroke-width=".8"/>
      <circle cx="60" cy="60" r="${R - 3.2}" fill="none" stroke="#56769F" stroke-width="1.1" opacity=".55"/>
      <circle cx="60" cy="60" r="${inner}" fill="${fill}"/><circle cx="60" cy="60" r="${inner}" fill="none" stroke="rgba(0,0,0,.09)" stroke-width="2"/>`;
  }
  function pot(R, inner) {
    return `<circle cx="62.5" cy="64" r="${R}" fill="${SHADOW}"/><circle cx="60" cy="60" r="${R}" fill="#6B3820"/><circle cx="60" cy="60" r="${R - 2.4}" fill="none" stroke="#91532F" stroke-width="3"/>
      <rect x="${60 - R - 5}" y="56" width="8" height="8" rx="3" fill="#6B3820"/><rect x="${60 + R - 3}" y="56" width="8" height="8" rx="3" fill="#6B3820"/>
      <circle cx="60" cy="60" r="${inner}" fill="url(#lq)"/>`;
  }
  const gloss = (r, o = 0.2) => `<ellipse cx="${f1(60 - r * 0.38)}" cy="${f1(60 - r * 0.42)}" rx="${f1(r * 0.34)}" ry="${f1(r * 0.13)}" transform="rotate(-35 ${f1(60 - r * 0.38)} ${f1(60 - r * 0.42)})" fill="#fff" opacity="${o}"/>`;

  function riceBase(r, color, grain, rnd, n = 70, edge) {
    let s = `<path transform="translate(60 60)" d="${blob(r, rnd, 10, 0.05)}" fill="${color}"/>`;
    for (let i = 0; i < n; i++) {
      const a = rnd() * 6.283, rr = Math.sqrt(rnd()) * r * 0.9;
      s += `<ellipse cx="${f1(60 + Math.cos(a) * rr)}" cy="${f1(60 + Math.sin(a) * rr)}" rx="1.5" ry=".62" transform="rotate(${Math.round(rnd() * 180)} ${f1(60 + Math.cos(a) * rr)} ${f1(60 + Math.sin(a) * rr)})" fill="${grain}"${edge ? ` stroke="${edge}" stroke-width=".35"` : ''}/>`;
    }
    return s + `<circle cx="60" cy="60" r="${r}" fill="none" stroke="rgba(0,0,0,.05)" stroke-width="3"/>`;
  }
  function noodleBase(r, color, shade, rnd, n = 16, w = 2) {
    let s = '';
    for (let i = 0; i < n; i++) {
      const a = rnd() * 6.283, rr = rnd() * r * 0.6;
      let x = 60 + Math.cos(a) * rr - r * 0.5, y = 60 + Math.sin(a) * rr;
      let d = `M${f1(x)} ${f1(y)}`;
      for (let k = 0; k < 4; k++) { const nx = x + r * 0.32, ny = y + (rnd() - 0.5) * r * 0.5; d += `Q${f1(x + r * 0.16)} ${f1(y + (rnd() - 0.5) * r * 0.7)} ${f1(nx)} ${f1(ny)}`; x = nx; y = ny; }
      const rot = Math.round(rnd() * 180);
      s += `<path d="${d}" transform="rotate(${rot} 60 60)" fill="none" stroke="${shade}" stroke-width="${w + 0.8}" stroke-linecap="round"/><path d="${d}" transform="rotate(${rot} 60 60)" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"/>`;
    }
    return s;
  }

  /* ---------- Bố cục từng món ----------
   * v: plate | bowl | pot | small | leaf | none · base: lớp nền · liq: màu nước canh/nước kho · glaze: lớp sốt trên đĩa
   * L: [loại miếng, số lượng, tỉ lệ, bán kính rải (0–1)] · at: [loại, x, y, góc, tỉ lệ] đặt cố định */
  const RICE = { base: 'rice' };
  const SPEC = {
    com_trang: { v: 'bowl', ...RICE },
    com_gao_lut: { v: 'bowl', base: 'riceBrown' },
    khoai_lang_luoc: { v: 'plate', at: [['sweetPotato', 48, 47, -30, 2.05], ['sweetPotato', 73, 64, 20, 1.9], ['sweetPotato', 48, 76, 70, 1.6]] },
    bun_tuoi: { v: 'plate', base: 'noodle' },
    thit_kho_trung: { v: 'pot', liq: '#7A3512', L: [['porkBellyK', 6, 1.15, 0.85], ['eggHalfK', 2, 1.25, 0.45], ['scallion', 8, 1, 0.9]] },
    thit_luoc: { v: 'plate', fan: ['porkSlice', 7, 1.55], dip: '#C57B2B' },
    thit_bam_rim: { v: 'plate', glaze: '#8E4A1E', L: [['crumbleK', 40, 1.15, 0.8], ['scallion', 9, 1, 0.8], ['pepper', 18, 1, 0.8]] },
    suon_ram: { v: 'plate', glaze: '#9C4E1E', L: [['rib', 7, 1.15, 0.78], ['garlic', 12, 1, 0.8]] },
    ga_kho_gung: { v: 'pot', liq: '#6A3210', L: [['chickenK', 7, 1.1, 0.8], ['ginger', 10, 1, 0.8]] },
    uc_ga_ap_chao: { v: 'plate', fan: ['chickenSlice', 6, 1.45], L: [['pepper', 16, 1, 0.6], ['garlic', 6, 1, 0.6]] },
    ga_xao_sa: { v: 'plate', L: [['chicken', 8, 1, 0.8], ['lemongrass', 22, 1, 0.85], ['chili', 6, 1, 0.8]] },
    bo_xao_dau_que: { v: 'plate', L: [['bean', 10, 1, 0.85], ['beef', 8, 1, 0.75], ['garlic', 10, 1, 0.8]] },
    ca_basa_kho: { v: 'pot', liq: '#74340F', L: [['fillet', 3, 1.2, 0.55], ['scallion', 8, 1, 0.85], ['pepper', 16, 1, 0.85]] },
    ca_nuc_kho_ca: { v: 'pot', liq: '#A9431D', at: [['fishK', 58, 50, -12, 1], ['fishK', 62, 71, 10, 1]], L: [['tomato', 5, 0.9, 0.9]] },
    ca_ro_phi_chien: { v: 'plate', at: [['fishFried', 60, 58, -20, 1]], L2: [['cucumber', 3, 0.9]], cuc: true },
    tom_rim: { v: 'plate', glaze: '#B44F28', L: [['shrimp', 9, 1.05, 0.8], ['garlic', 10, 1, 0.8], ['scallion', 5, 1, 0.8]] },
    muc_xao_ca: { v: 'plate', glaze: '#D0563A', L: [['squid', 9, 1.05, 0.8], ['tomato', 5, 0.9, 0.8], ['scallion', 6, 1, 0.8]] },
    trung_chien: { v: 'plate', base: 'omelette' },
    trung_hap_thit: { v: 'bowl', base: 'custard', L: [['crumbleP', 16, 0.9, 0.6], ['scallion', 9, 1, 0.7]] },
    trung_cuon_rau: { v: 'plate', L: [['eggRoll', 7, 1.05, 0.7]] },
    dau_hu_sot_ca: { v: 'plate', glaze: '#C94A2B', L: [['tofuF', 6, 1.15, 0.72], ['tomato', 4, 0.85, 0.8], ['scallion', 8, 1, 0.8]] },
    dau_hu_nhoi_thit: { v: 'plate', glaze: '#C94A2B', L: [['tofuStuffed', 5, 1.2, 0.65], ['scallion', 7, 1, 0.8]] },
    dau_hu_chien_sa: { v: 'plate', L: [['tofuF', 8, 1.05, 0.78], ['lemongrass', 22, 1, 0.85]] },
    dau_hu_kho_nam: { v: 'pot', liq: '#6A3814', L: [['tofuK', 5, 1.05, 0.72], ['mushroom', 6, 1, 0.8]] },
    rau_muong_xao_toi: { v: 'plate', L: [['mgStem', 22, 1, 0.75], ['mgLeaf', 14, 1, 0.8], ['garlic', 16, 1, 0.75]] },
    rau_muong_luoc: { v: 'plate', L: [['mgStemB', 22, 1, 0.72], ['mgLeafB', 12, 1, 0.75]], dip: '#C57B2B' },
    cai_ngot_xao: { v: 'plate', L: [['bokchoy', 10, 1.1, 0.72], ['garlic', 12, 1, 0.75]] },
    bap_cai_luoc: { v: 'plate', L: [['cabbage', 10, 1.1, 0.72]], dip: '#C57B2B' },
    canh_bi_do_thit: { v: 'bowl', liq: '#E6B565', L: [['pumpkin', 8, 1, 0.75], ['crumbleP', 12, 0.85, 0.75], ['scallion', 9, 1, 0.85]] },
    canh_bi_xanh_thit: { v: 'bowl', liq: '#E3D7AC', L: [['gourd', 8, 1, 0.75], ['crumbleP', 12, 0.85, 0.75], ['scallion', 9, 1, 0.85]] },
    canh_rau_ngot: { v: 'bowl', liq: '#D3D29C', L: [['smallLeaf', 46, 1, 0.85], ['crumbleP', 12, 0.85, 0.75]] },
    canh_muop_nam: { v: 'bowl', liq: '#E0D9AE', L: [['loofah', 8, 1, 0.75], ['mushroom', 4, 0.9, 0.7], ['scallion', 9, 1, 0.85]] },
    canh_cai_thao_dau_hu: { v: 'bowl', liq: '#E6DCB8', L: [['napa', 6, 1, 0.72], ['tofuW', 5, 0.9, 0.7], ['scallion', 9, 1, 0.85]] },
    canh_ca_chua_trung: { v: 'bowl', liq: '#E2844B', L: [['eggRibbon', 12, 1, 0.75], ['tomato', 5, 0.85, 0.75], ['scallion', 10, 1, 0.85]] },
    su_su_xao_ca_rot: { v: 'plate', L: [['stripG', 28, 1, 0.8], ['stripO', 13, 1, 0.8], ['garlic', 8, 1, 0.8]] },
    gia_xao_dau_hu: { v: 'plate', L: [['sprout', 34, 1, 0.8], ['tofuStrip', 9, 1, 0.72], ['scallion', 6, 1, 0.8]] },
    bong_cai_luoc: { v: 'plate', L: [['floret', 8, 1.25, 0.68]] },
    dua_leo_ca_chua: { v: 'plate', L: [['cucumber', 8, 1.15, 0.78], ['tomatoSlice', 6, 1.1, 0.78]] },
    dau_que_xao: { v: 'plate', L: [['bean', 20, 1, 0.8], ['garlic', 16, 1, 0.8]] },
    canh_khoai_ca_rot: { v: 'bowl', liq: '#E8C68A', L: [['potato', 7, 1, 0.72], ['carrot', 8, 1, 0.75], ['scallion', 9, 1, 0.85]] },
    banh_mi_op_la: { v: 'plate', at: [['baguette', 46, 46, -38, 1.42], ['friedEgg', 78, 66, 10, 0.95], ['friedEgg', 62, 87, -15, 0.85], ['cucumber', 32, 80, 0, 0.9], ['cucumber', 40, 89, 0, 0.9], ['cucumber', 26, 71, 0, 0.85]] },
    xoi_dau_phong: { v: 'leaf', base: 'sticky', L: [['peanut', 12, 0.9, 0.6], ['sesame', 26, 1, 0.6], ['sesameW', 18, 1, 0.6]] },
    chao_thit_bam: { v: 'bowl', base: 'porridge', L: [['crumbleP', 14, 0.95, 0.55], ['scallion', 12, 1, 0.7], ['pepper', 24, 1, 0.6]] },
    yen_mach_sua_chuoi: { v: 'bowl', base: 'oat', L: [['bananaSlice', 7, 1.1, 0.55]] },
    bun_thit_xao: { v: 'bowl', base: 'noodleBowl', L: [['porkStir', 8, 1, 0.5], ['sprout', 12, 1, 0.8], ['cucumberStrip', 9, 1, 0.8], ['scallion', 6, 1, 0.6]] },
    khoai_lang_sua: { v: 'plate', at: [['sweetPotato', 44, 54, -35, 1.8], ['sweetPotato', 56, 79, 15, 1.6]], glass: '#FAF8F2' },
    mi_xao_trung: { v: 'plate', base: 'noodleY', L: [['bokchoy', 6, 0.95, 0.75], ['scramble', 12, 1, 0.7]] },
    com_chien_trung: { v: 'plate', base: 'friedRice', L: [['scramble', 12, 0.95, 0.65], ['carrotDice', 16, 1, 0.65], ['beanDice', 16, 1, 0.65], ['scallion', 8, 1, 0.65]] },
    banh_mi_dau_hu: { v: 'plate', at: [['baguette', 57, 54, -30, 1.5]], bmFill: true },
    pho_ga: { v: 'bowl', base: 'pho', L: [['chickenShred', 14, 1, 0.5], ['scallion', 16, 1, 0.75], ['ginger', 6, 1, 0.6]] },
    chao_dau_xanh: { v: 'bowl', base: 'porridgeY', L: [['mungBit', 40, 1, 0.8]] },
    an_chuoi: { v: 'small', at: [['banana', 60, 60, -20, 2.15]] },
    an_sua_chua: { v: 'none', cup: 'yogurt' },
    an_sua_tuoi: { v: 'none', cup: 'milk' },
    an_dau_phong: { v: 'small', L: [['peanut', 30, 1.1, 0.75]] },
    an_cam: { v: 'small', at: [['orangeHalf', 49, 52, 0, 1.15], ['orangeHalf', 71, 70, 30, 1.05]] },
    an_hat_dieu: { v: 'small', L: [['cashew', 18, 1.25, 0.72]] },
    an_du_du: { v: 'small', at: [['papaya', 58, 46, -10, 1.4], ['papaya', 62, 64, 5, 1.4], ['papaya', 58, 81, -5, 1.2]] },
    an_sua_dau_nanh: { v: 'none', cup: 'soy' },
    an_khoai_lang: { v: 'small', at: [['sweetPotato', 52, 50, -30, 2], ['sweetPotato', 69, 71, 20, 1.75]] },
    an_dua_hau: { v: 'small', at: [['watermelon', 47, 60, -18, 1.25], ['watermelon', 62, 56, 4, 1.25], ['watermelon', 77, 62, 22, 1.15]] }
  };
  // Món mới không có trong SPEC: tự ghép theo nguyên liệu
  const AUTO = { thit_ba_roi: 'porkBellyK', thit_nac_vai: 'porkStir', thit_xay: 'crumbleK', suon_non: 'rib', uc_ga: 'chicken', dui_ga: 'chicken', thit_bo: 'beef', ca_basa: 'fillet', ca_nuc: 'fishK', ca_ro_phi: 'fishK', tom_the: 'shrimp', muc: 'squid', trung_ga: 'scramble', dau_hu: 'tofuF', rau_muong: 'mgStem', cai_ngot: 'bokchoy', rau_ngot: 'smallLeaf', cai_thao: 'napa', bap_cai: 'cabbage', bong_cai: 'floret', bi_do: 'pumpkin', bi_xanh: 'gourd', muop: 'loofah', su_su: 'stripG', ca_rot: 'carrot', khoai_tay: 'potato', ca_chua: 'tomato', dua_leo: 'cucumber', dau_que: 'bean', gia_do: 'sprout', nam_rom: 'mushroom', hanh_la: 'scallion', tieu: 'pepper', toi: 'garlic', sa: 'lemongrass', gung: 'ginger' };
  function autoSpec(d) {
    const L = d.items.filter(([id]) => AUTO[id]).map(([id]) => [AUTO[id], ['hanh_la', 'tieu', 'toi', 'sa', 'gung'].includes(id) ? 12 : 6, 1, 0.8]);
    return d.sub === 'canh' ? { v: 'bowl', liq: '#E3D7AC', L } : d.sub === 'kho' ? { v: 'pot', liq: '#74340F', L } : { v: 'plate', L };
  }

  function dishBody(d) {
    const s = SPEC[d.id] || autoSpec(d), rnd = rng('dish:' + d.id);
    let defs = '', out = '';
    let rf = 30;
    if (s.v === 'plate') { out += plate(50); rf = 30; }
    else if (s.v === 'small') { out += plate(44); rf = 26; }
    else if (s.v === 'leaf') {
      out += plate(50) + `<path transform="translate(60 60) rotate(-28)" d="M-44 0Q-10 -34 44 0Q-10 34 -44 0Z" fill="#5E9442"/><path transform="translate(60 60) rotate(-28)" d="M-40 0H40" stroke="#86B865" stroke-width="1.2"/>`
        + [-24, -8, 8, 24].map(x => `<path transform="translate(60 60) rotate(-28)" d="M${x} 0L${x + 10} -16M${x} 0L${x + 10} 16" stroke="#86B865" stroke-width=".7"/>`).join('');
      rf = 26;
    } else if (s.v === 'bowl') {
      const liq = s.liq || ({ rice: '#F4F0E6', riceBrown: '#E3CDA8', custard: '#F0C24A', porridge: '#EDE3CB', porridgeY: '#E9D69C', oat: '#F3EFE5', pho: '#E4C07E', noodleBowl: '#F1EDE2' })[s.base] || '#EDE3CB';
      defs += liquidDefs(liq);
      out += bowl(48, 42, 'url(#lq)');
      if (s.liq || ['custard', 'porridge', 'porridgeY', 'oat', 'pho'].includes(s.base)) out += gloss(42, s.base === 'custard' ? 0.25 : 0.16);
      rf = 33;
    } else if (s.v === 'pot') { defs += liquidDefs(s.liq || '#74340F'); out += pot(47, 40); rf = 30; }

    if (s.v === 'bowl' || s.v === 'pot') defs += `<clipPath id="cf"><circle cx="60" cy="60" r="${s.v === 'bowl' ? 42 : 40}"/></clipPath>`;
    else defs += `<clipPath id="cf"><circle cx="60" cy="60" r="${s.v === 'small' ? 41 : 47}"/></clipPath>`;

    // lớp nền
    let base = '';
    if (s.glaze) base += `<path transform="translate(60 60)" d="${blob(rf + 3, rnd, 9, 0.12)}" fill="${s.glaze}" opacity=".55"/>`;
    switch (s.base) {
      case 'rice': base += riceBase(36, '#F1ECE0', '#FFFFFF', rnd, 110, '#E2DACA'); break;
      case 'riceBrown': base += riceBase(36, '#D9BE93', '#C7A57A', rnd, 90); break;
      case 'sticky': base += riceBase(30, '#F3EEE3', '#FFFFFF', rnd, 70, '#E2DACA'); break;
      case 'friedRice': base += riceBase(31, '#EACB80', '#F5DE9F', rnd, 80); break;
      case 'noodle': base += noodleBase(30, '#F7F3E8', '#DCD4C3', rnd, 20); break;
      case 'noodleY': base += noodleBase(30, '#EDC45B', '#C99A33', rnd, 18); break;
      case 'noodleBowl': base += noodleBase(34, '#F8F5EC', '#DED6C6', rnd, 20); break;
      case 'pho': base += `<g opacity=".9">${noodleBase(30, '#F7F2E4', '#D8C79E', rnd, 12, 2.6)}</g>`; break;
      case 'omelette': base += `<circle cx="60" cy="60" r="29" fill="#D9982E"/><path transform="translate(60 60)" d="${blob(27, rnd, 11, 0.04)}" fill="#F2C54B"/>`
        + Array.from({ length: 14 }, () => { const a = rnd() * 6.28, r = Math.sqrt(rnd()) * 22; return g(60 + Math.cos(a) * r, 60 + Math.sin(a) * r, rnd() * 180, 1, `<ellipse rx="${f1(2 + rnd() * 2)}" ry="${f1(1 + rnd())}" fill="#E1A733" opacity=".7"/>`); }).join('')
        + Array.from({ length: 16 }, () => { const a = rnd() * 6.28, r = Math.sqrt(rnd()) * 23; return g(60 + Math.cos(a) * r, 60 + Math.sin(a) * r, 0, 1, P.scallion()); }).join(''); break;
      case 'porridge': base += Array.from({ length: 6 }, (_, i) => `<path d="M${36 + i * 8} ${44 + (i % 2) * 6}q6 -3 12 0" stroke="#F7F1E2" stroke-width="1.4" fill="none" stroke-linecap="round" opacity=".8"/>`).join(''); break;
      case 'oat': base += Array.from({ length: 46 }, () => { const a = rnd() * 6.28, r = Math.sqrt(rnd()) * 36; return g(60 + Math.cos(a) * r, 60 + Math.sin(a) * r, rnd() * 180, 1, P.oat()); }).join(''); break;
      case 'custard': base += Array.from({ length: 8 }, () => { const a = rnd() * 6.28, r = Math.sqrt(rnd()) * 30; return `<circle cx="${f1(60 + Math.cos(a) * r)}" cy="${f1(60 + Math.sin(a) * r)}" r="${f1(0.6 + rnd())}" fill="#F7DA86"/>`; }).join(''); break;
    }
    out += `<g clip-path="url(#cf)">${base}`;

    // miếng xếp hình quạt
    if (s.fan) {
      const [type, n, sc] = s.fan;
      for (let i = 0; i < n; i++) { const t = i - (n - 1) / 2; out += g(58 + t * 5.4, 57 + t * 3.3, -58 + t * 3, sc, P[type]()); }
    }
    (s.at || []).forEach(([type, x, y, r, sc]) => { out += g(x, y, r, sc, P[type]()); });
    (s.L || []).forEach(([type, n, sc, rad]) => {
      spots(n, rf * (rad || 1), rnd).forEach(([x, y]) => { out += g(x, y, rnd() * 360, sc * (0.88 + rnd() * 0.24), P[type]()); });
    });
    if (s.cuc) [[84, 76], [90, 66], [80, 86]].forEach(([x, y]) => { out += g(x, y, 0, 0.85, P.cucumber()); });
    if (s.bmFill) {
      out += g(57, 54, -30, 1.5, `<rect x="-17" y="-2.4" width="34" height="4.8" rx="2.4" fill="#C94A2B"/>${[-11, -3, 5, 12].map(x => `<rect x="${x - 2.6}" y="-2.6" width="5.2" height="5.2" rx="1" fill="#E6AF55"/>`).join('')}`);
      [[76, 84], [85, 76], [67, 91]].forEach(([x, y]) => { out += g(x, y, 0, 0.85, P.cucumber()); });
    }
    out += '</g>';
    if (s.dip) out += `<g transform="translate(97 97)"><circle cx="1.2" cy="1.8" r="12" fill="${SHADOW}"/><circle r="12" fill="#F7F4EF" stroke="#D8D0C3" stroke-width=".7"/><circle r="9" fill="${s.dip}"/><ellipse cx="-3" cy="-3" rx="3.2" ry="1.3" transform="rotate(-35 -3 -3)" fill="#fff" opacity=".25"/>${[[-2, 1], [2, -1], [0, 3], [3, 2.6]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".9" fill="#F3E6C4"/>`).join('')}<circle cx="-3" cy="3" r="1.3" fill="#D6352A"/></g>`;
    if (s.glass) out += `<g transform="translate(88 40)"><circle cx="1.5" cy="2" r="17" fill="${SHADOW}"/><circle r="17" fill="#E8EEF2" stroke="#C6D0D8" stroke-width=".8"/><circle r="14.5" fill="${s.glass}"/><ellipse cx="-5" cy="-5.5" rx="5" ry="2" transform="rotate(-40 -5 -5.5)" fill="#fff" opacity=".8"/></g>`;
    if (s.cup) {
      if (s.cup === 'yogurt') out += `<circle cx="62.5" cy="64" r="36" fill="${SHADOW}"/><circle cx="60" cy="60" r="36" fill="#FFFFFF" stroke="#D9D3C8" stroke-width="1"/><circle cx="60" cy="60" r="31" fill="#FBF8F1"/><circle cx="60" cy="60" r="31" fill="none" stroke="#EDE7DC" stroke-width="2"/><path d="M44 54q8 -6 16 0t16 0M48 66q8 -5 14 0t12 0" stroke="#F1EBDF" stroke-width="2" fill="none" stroke-linecap="round"/><rect x="58" y="20" width="44" height="7" rx="3.5" transform="rotate(35 58 20)" fill="#C9CED3"/><ellipse cx="62" cy="40" rx="7" ry="10" transform="rotate(35 62 40)" fill="#D9DDE1"/>`;
      else { const c = s.cup === 'soy' ? '#EBDCB8' : '#FAF8F2'; out += `<circle cx="62.5" cy="64" r="34" fill="${SHADOW}"/><circle cx="60" cy="60" r="34" fill="#E8EEF2" stroke="#C6D0D8" stroke-width="1"/><circle cx="60" cy="60" r="29" fill="${c}"/><circle cx="60" cy="60" r="29" fill="none" stroke="${mix(c, '#000000', 0.06)}" stroke-width="2"/><ellipse cx="49" cy="47" rx="9" ry="3.4" transform="rotate(-40 49 47)" fill="#fff" opacity=".75"/>`; }
    }
    return { defs, out };
  }

  /* ---------- Biểu tượng nguyên liệu (khung 48×48) ---------- */
  const at = (x, y, r, s, k) => g(x, y, r, s, P[k]());
  const sh = (rx = 15, cy = 41) => `<ellipse cx="24" cy="${cy}" rx="${rx}" ry="2.6" fill="${SHADOW}"/>`;
  const ICON = {
    thit_ba_roi: () => sh() + `<rect x="9" y="15" width="30" height="20" rx="3" fill="#E59F90"/><rect x="9" y="15" width="30" height="3.2" rx="1.6" fill="#F4DAC8"/><rect x="9" y="21" width="30" height="3.4" fill="#F8EBE2"/><rect x="9" y="28.6" width="30" height="2.6" fill="#F8EBE2"/><rect x="12" y="25" width="10" height="1.4" rx=".7" fill="#C97666" opacity=".6"/>`,
    thit_nac_vai: () => sh() + `<path d="M8 22Q10 12 24 13Q39 13 40 23Q41 34 26 35Q9 36 8 22Z" fill="#D7766A"/><path d="M14 19Q22 23 32 18M13 27Q24 25 35 29" stroke="#F1C3B6" stroke-width="1.3" fill="none" stroke-linecap="round"/>`,
    thit_xay: () => sh() + `<path d="M9 30Q8 17 24 16Q40 16 39 30Q31 36 24 35Q15 36 9 30Z" fill="#D88A7C"/>` + Array.from({ length: 22 }, (_, i) => `<circle cx="${12 + (i * 7) % 25}" cy="${20 + (i * 5) % 13}" r="1.1" fill="${i % 2 ? '#C26F61' : '#EDB5A8'}"/>`).join(''),
    suon_non: () => sh() + [0, 1, 2].map(i => `<rect x="8" y="${14 + i * 7.5}" width="26" height="6" rx="3" fill="#DE8D7F"/><rect x="33" y="${15 + i * 7.5}" width="7" height="4" rx="2" fill="#F2E7D5"/>`).join(''),
    uc_ga: () => sh() + `<path d="M8 24Q8 13 22 13Q38 14 40 26Q39 34 26 34Q10 34 8 24Z" fill="#F1C4B2"/><path d="M14 20Q24 17 34 22" stroke="#FBE1D6" stroke-width="2" fill="none" stroke-linecap="round"/>`,
    dui_ga: () => sh() + `<path d="M10 28Q8 15 20 13Q31 12 33 22Q34 30 24 33Q14 36 10 28Z" fill="#EDBFA5"/><rect x="29" y="26" width="9" height="4" rx="2" transform="rotate(35 29 26)" fill="#F3E7D4"/><circle cx="38.5" cy="34" r="2.6" fill="#F3E7D4"/><path d="M14 20Q20 17 27 19" stroke="#F8D8C6" stroke-width="2" fill="none" stroke-linecap="round"/>`,
    thit_bo: () => sh() + `<path d="M8 22Q10 12 24 13Q39 13 40 23Q41 34 26 35Q9 36 8 22Z" fill="#A43A30"/><path d="M14 19Q22 23 32 18M13 27Q24 25 35 29M20 15Q18 22 22 33" stroke="#E7A598" stroke-width="1.1" fill="none" stroke-linecap="round"/>`,
    ca_basa: () => sh() + `<path d="M6 26Q8 15 24 15Q38 15 42 22Q38 31 24 33Q8 34 6 26Z" fill="#F4D8C9"/><path d="M14 20Q16 26 13 31M21 17Q23 24 20 32M28 17Q30 24 27 31" stroke="#E8BEAC" stroke-width="1" fill="none"/>`,
    ca_nuc: () => sh(16) + g(24, 24, 0, 1, fish(38, '#5C7A90', '#C9D4DB', '#3E5A6E', '#4B677C')),
    ca_ro_phi: () => sh(16) + g(24, 24, 0, 1, fish(38, '#7A807A', '#C4C9C0', '#565C56', '#6A706A')),
    tom_the: () => sh(13) + at(20, 22, -20, 2, 'shrimp'),
    muc: () => sh() + `<path d="M6 20Q4 24 6 28L32 27Q38 24 32 21Z" fill="#EED4D8" stroke="#D3A9B0" stroke-width=".8"/><path d="M30 20L40 15L37 24L40 33L30 28Z" fill="#E6C3C9" stroke="#D3A9B0" stroke-width=".8"/>${[[12, 23], [18, 25], [24, 22], [15, 27]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1" fill="#C2808C"/>`).join('')}<path d="M6 21L2 18M6 24L1 24M6 27L2 30" stroke="#D9B3B9" stroke-width="1.4" stroke-linecap="round"/>`,
    trung_ga: () => sh(14) + `<ellipse cx="19" cy="25" rx="8" ry="10" fill="#EFD3AE"/><ellipse cx="30" cy="27" rx="7.4" ry="9.4" fill="#E8C89F"/><ellipse cx="16.5" cy="21" rx="2.4" ry="3.4" fill="#FBEBD6"/><ellipse cx="28" cy="23" rx="2" ry="3" fill="#F6E0C5"/>`,
    dau_hu: () => sh() + `<rect x="9" y="14" width="30" height="22" rx="2.5" fill="#F5EFE1" stroke="#DDD1BA" stroke-width="1"/><rect x="12" y="17" width="12" height="3" rx="1.5" fill="#FFFFFF"/>`,
    gao: () => sh() + `<path d="M7 33Q8 15 24 14Q40 15 41 33Z" fill="#EAE3D2" stroke="#D9CFBB" stroke-width=".8"/>` + Array.from({ length: 26 }, (_, i) => `<ellipse cx="${11 + (i * 11) % 27}" cy="${19 + (i * 7) % 13}" rx="1.6" ry=".7" transform="rotate(${(i * 47) % 180} ${11 + (i * 11) % 27} ${19 + (i * 7) % 13})" fill="#FFFFFF" stroke="#E2DACB" stroke-width=".3"/>`).join(''),
    gao_lut: () => sh() + `<path d="M7 33Q8 15 24 14Q40 15 41 33Z" fill="#CFAE80"/>` + Array.from({ length: 26 }, (_, i) => `<ellipse cx="${11 + (i * 11) % 27}" cy="${19 + (i * 7) % 13}" rx="1.6" ry=".7" transform="rotate(${(i * 47) % 180} ${11 + (i * 11) % 27} ${19 + (i * 7) % 13})" fill="#B88E5C"/>`).join(''),
    nep: () => sh() + `<path d="M7 33Q8 15 24 14Q40 15 41 33Z" fill="#EFEADF" stroke="#D9CFBB" stroke-width=".8"/>` + Array.from({ length: 24 }, (_, i) => `<ellipse cx="${11 + (i * 11) % 27}" cy="${19 + (i * 7) % 13}" rx="1.3" ry=".9" fill="#FFFFFF" stroke="#E6DFD2" stroke-width=".3"/>`).join(''),
    bun: () => sh() + `<circle cx="24" cy="25" r="14" fill="#EDE7DA"/>` + Array.from({ length: 9 }, (_, i) => `<path d="M${12 + i} ${18 + i * 1.6}Q${20 + i} ${12 + i * 2} ${28 + i * .4} ${20 + i * 1.4}T${36 - i * .6} ${26 + i}" stroke="#FAF7F0" stroke-width="1.4" fill="none" stroke-linecap="round"/>`).join(''),
    banh_pho: () => sh() + [0, 1, 2, 3].map(i => `<rect x="${8 + i * 2}" y="${15 + i * 5}" width="${30 - i * 3}" height="4.4" rx="2" fill="${i % 2 ? '#F4EFE3' : '#FBF8F1'}" stroke="#E2DACB" stroke-width=".4"/>`).join(''),
    mi_trung: () => sh() + `<circle cx="24" cy="25" r="14" fill="#E3B54C"/>` + Array.from({ length: 9 }, (_, i) => `<path d="M${12 + i} ${18 + i * 1.6}Q${20 + i} ${12 + i * 2} ${28 + i * .4} ${20 + i * 1.4}T${36 - i * .6} ${26 + i}" stroke="#F2D27A" stroke-width="1.3" fill="none" stroke-linecap="round"/>`).join(''),
    banh_mi: () => sh(18) + at(24, 25, -18, 0.82, 'baguette'),
    yen_mach: () => sh() + `<path d="M7 33Q8 16 24 15Q40 16 41 33Z" fill="#E8D7B3"/>` + Array.from({ length: 16 }, (_, i) => g(11 + (i * 11) % 27, 20 + (i * 7) % 12, i * 40, 1.1, P.oat())).join(''),
    khoai_lang: () => sh() + `<path d="M6 26Q9 16 22 16Q37 16 42 24Q38 32 23 33Q9 34 6 26Z" fill="#8C3E66"/><path d="M12 22Q20 19 30 21" stroke="#A95A82" stroke-width="2" fill="none" stroke-linecap="round"/><path d="M42 24L45 23" stroke="#6B4E2A" stroke-width="1.4" stroke-linecap="round"/>`,
    rau_muong: () => sh() + [0, 1, 2, 3, 4].map(i => `<path d="M${16 + i * 3} 40Q${18 + i * 2} 24 ${12 + i * 5} 9" stroke="#6CA83F" stroke-width="1.6" fill="none"/>`).join('') + [[11, 12, -60], [19, 10, -80], [26, 12, -100], [32, 15, -120], [14, 20, -40], [30, 22, -140]].map(([x, y, r]) => g(x, y, r, 0.8, P.mgLeaf())).join('') + `<rect x="17" y="30" width="16" height="3" rx="1" fill="#C9A66B"/>`,
    cai_ngot: () => sh() + `<path d="M21 40L20 26M24 40L24 24M27 40L28 26" stroke="#CFE3A0" stroke-width="3.2" stroke-linecap="round"/>` + [[16, 18, -110], [24, 14, -90], [32, 18, -70], [19, 24, -130], [29, 24, -50]].map(([x, y, r]) => g(x, y, r, 1.1, `<path d="M0 0Q4 -6 11 -3Q13 0 11 3Q4 6 0 0Z" fill="#3A8433"/>`)).join(''),
    rau_ngot: () => sh() + `<path d="M10 38Q22 26 36 10" stroke="#6E9C45" stroke-width="1.4" fill="none"/>` + [[14, 33], [18, 29], [22, 25], [26, 21], [30, 17], [34, 13]].map(([x, y], i) => g(x, y, i % 2 ? -10 : 170, 1.6, P.smallLeaf())).join(''),
    cai_thao: () => sh() + `<path d="M12 38Q8 20 16 10Q24 4 32 10Q40 20 36 38Z" fill="#E7EFC6"/><path d="M14 18Q16 8 24 7Q32 8 34 18Q30 14 24 15Q18 14 14 18Z" fill="#A9CB6A"/><path d="M24 15V38M18 20Q20 30 19 38M30 20Q28 30 29 38" stroke="#F7F8EC" stroke-width="2" fill="none"/>`,
    bap_cai: () => sh() + `<circle cx="24" cy="25" r="15" fill="#B7D488"/><path d="M12 22Q24 12 36 22M11 29Q24 20 37 29M24 10Q18 25 24 40" stroke="#D7E8B6" stroke-width="1.4" fill="none"/>`,
    bong_cai: () => sh(13) + at(24, 23, 0, 2.3, 'floret'),
    bi_do: () => sh() + `<path d="M7 30Q10 12 24 12Q38 12 41 30Q24 38 7 30Z" fill="#E58A26"/><path d="M7 30Q24 38 41 30" stroke="#6F7E3A" stroke-width="2.4" fill="none"/><path d="M16 24Q24 18 32 24" stroke="#F1A94C" stroke-width="5" fill="none" stroke-linecap="round"/>`,
    bi_xanh: () => sh() + `<rect x="6" y="17" width="34" height="15" rx="7.5" fill="#5D8E46"/><ellipse cx="38" cy="24.5" rx="4" ry="7.5" fill="#E4EFCF"/>${[[12, 22], [18, 27], [24, 21], [29, 27]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".9" fill="#9BBF7C"/>`).join('')}`,
    muop: () => sh() + `<path d="M5 26Q8 18 24 18Q40 18 43 24Q40 32 24 32Q8 32 5 26Z" fill="#7BA04C"/><path d="M8 22H40M7 26H42M8 30H40" stroke="#5E8338" stroke-width=".9"/>`,
    su_su: () => sh(13) + `<path d="M24 9Q34 10 36 24Q37 37 24 38Q11 37 12 24Q14 10 24 9Z" fill="#BFD88B"/><path d="M24 12V36M18 15Q16 26 19 36M30 15Q32 26 29 36" stroke="#A3C26C" stroke-width="1.1" fill="none"/>`,
    ca_rot: () => sh() + `<path d="M8 22Q10 17 16 17L40 23Q41 25 40 27L16 32Q10 32 8 27Z" fill="#EC7B2A"/><path d="M8 21L2 15M8 24L1 22M9 27L3 31" stroke="#4E9A3A" stroke-width="2" stroke-linecap="round"/><path d="M18 21L19 24M26 22L27 25M33 24L34 26" stroke="#C9601D" stroke-width=".8"/>`,
    khoai_tay: () => sh() + `<path d="M8 25Q9 14 23 14Q39 14 40 25Q39 35 24 35Q9 35 8 25Z" fill="#D8B074"/>${[[16, 21], [28, 19], [33, 28], [19, 30]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1" fill="#B88F55"/>`).join('')}`,
    ca_chua: () => sh(13) + `<circle cx="24" cy="26" r="13" fill="#DC4632"/><ellipse cx="19" cy="21" rx="4" ry="2.4" fill="#EC7A62" opacity=".7"/><path d="M24 14L20 11M24 14L28 11M24 14L24 9M24 14L18 15M24 14L30 15" stroke="#3F8530" stroke-width="1.8" stroke-linecap="round"/>`,
    dua_leo: () => sh() + `<rect x="5" y="18" width="38" height="12" rx="6" fill="#4C8B3A"/><ellipse cx="40" cy="24" rx="3" ry="6" fill="#DDEBBE"/>${[[11, 21], [17, 27], [23, 21], [29, 27], [34, 21]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".8" fill="#7AAF62"/>`).join('')}`,
    dau_que: () => sh() + [0, 1, 2, 3].map(i => `<path d="M${6 + i} ${16 + i * 5}Q24 ${12 + i * 5} ${42 - i} ${18 + i * 5}" stroke="${i % 2 ? '#5A9A37' : '#6AAA45'}" stroke-width="3.4" fill="none" stroke-linecap="round"/>`).join(''),
    gia_do: () => sh() + Array.from({ length: 12 }, (_, i) => g(14 + (i * 7) % 20, 16 + (i * 5) % 18, (i * 37) % 180, 1.3, P.sprout())).join(''),
    nam_rom: () => sh(14) + [[17, 26, 1], [30, 24, 1.1], [24, 32, 0.9]].map(([x, y, s]) => g(x, y, 0, s, `<ellipse rx="6" ry="7.5" fill="#E7DCCB"/><path d="M-6 -1Q-6 -7.5 0 -7.5Q6 -7.5 6 -1Q0 -3 -6 -1Z" fill="#5E4D42"/>`)).join(''),
    chuoi: () => sh(16) + at(24, 24, -10, 1.3, 'banana'),
    cam: () => sh(13) + `<circle cx="24" cy="26" r="13" fill="#EE8C25"/>${[[19, 22], [27, 20], [30, 29], [20, 31], [24, 26]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".6" fill="#D97412"/>`).join('')}<path d="M24 13Q30 7 35 10Q30 15 24 13Z" fill="#4E8F38"/>`,
    du_du: () => sh() + `<path d="M6 24Q8 13 24 13Q40 13 42 24Q40 35 24 35Q8 35 6 24Z" fill="#7FA347"/><path d="M8 24Q10 15 24 15Q38 15 40 24Q38 33 24 33Q10 33 8 24Z" fill="#F08B3E"/><ellipse cx="24" cy="24" rx="9" ry="4.6" fill="#F5B272"/>${[[18, 24], [21, 22.6], [24, 25], [27, 22.8], [30, 24.6], [22, 26], [26, 26.6]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.1" fill="#2A2420"/>`).join('')}`,
    dua_hau: () => sh(14) + at(24, 23, 0, 1.6, 'watermelon'),
    sua_tuoi: () => sh(11) + `<path d="M14 16L24 8L34 16Z" fill="#E6EBEF"/><rect x="14" y="16" width="20" height="25" rx="1.5" fill="#FFFFFF" stroke="#CDD5DC" stroke-width=".8"/><rect x="14" y="25" width="20" height="7" fill="#4F83BF"/><path d="M19 13.5L29 13.5" stroke="#CDD5DC" stroke-width=".8"/>`,
    sua_chua: () => sh(11) + `<path d="M13 16H35L32 40H16Z" fill="#FFFFFF" stroke="#D3CEC6" stroke-width=".8"/><rect x="12" y="13" width="24" height="4" rx="1.5" fill="#E7E2DA"/><path d="M14.4 24H33.6L32.9 30H15.1Z" fill="#D9899B"/>`,
    sua_dau_nanh: () => sh(11) + `<rect x="15" y="11" width="18" height="30" rx="1.5" fill="#FFFDF7" stroke="#D8CFBF" stroke-width=".8"/><rect x="15" y="22" width="18" height="9" fill="#D4AE62"/><rect x="27" y="7" width="2" height="6" rx="1" fill="#C9CED3"/>`,
    dau_phong: () => sh() + Array.from({ length: 14 }, (_, i) => g(12 + (i * 9) % 24, 18 + (i * 5) % 16, (i * 41) % 180, 1.7, P.peanut())).join(''),
    hat_dieu: () => sh() + Array.from({ length: 9 }, (_, i) => g(13 + (i * 11) % 23, 19 + (i * 7) % 14, (i * 53) % 360, 1.7, P.cashew())).join(''),
    dau_xanh: () => sh() + `<path d="M7 33Q8 16 24 15Q40 16 41 33Z" fill="#E7CC5C"/>` + Array.from({ length: 26 }, (_, i) => `<circle cx="${11 + (i * 11) % 27}" cy="${20 + (i * 7) % 12}" r="1.3" fill="${i % 3 ? '#F0D872' : '#D9BC48'}"/>`).join(''),
    me: () => sh() + `<path d="M7 33Q8 17 24 16Q40 17 41 33Z" fill="#E9DDC3"/>` + Array.from({ length: 34 }, (_, i) => g(10 + (i * 11) % 28, 20 + (i * 7) % 12, (i * 37) % 180, 1, P.sesameW())).join(''),
    dau_an: () => bottle('#E9C23C', '#2F6B45', '#FFFFFF'),
    nuoc_mam: () => bottle('#A8621B', '#B42F24', '#F3E7CF'),
    nuoc_tuong: () => bottle('#3B2216', '#2C2C2C', '#F1E9DA'),
    dau_hao: () => bottle('#4A2A1A', '#B42F24', '#E9C46A'),
    duong: () => smallBowl('#FFFFFF', Array.from({ length: 12 }, (_, i) => `<rect x="${12 + (i * 7) % 24}" y="${22 + (i * 3) % 6}" width="1.6" height="1.6" fill="#EDEBE6" transform="rotate(20 ${12 + (i * 7) % 24} ${22 + (i * 3) % 6})"/>`).join('')),
    muoi: () => smallBowl('#F7F8F9', Array.from({ length: 12 }, (_, i) => `<circle cx="${12 + (i * 7) % 24}" cy="${22 + (i * 3) % 6}" r=".7" fill="#D9DDE1"/>`).join('')),
    tieu: () => smallBowl('#5A4A3E', Array.from({ length: 16 }, (_, i) => `<circle cx="${11 + (i * 7) % 26}" cy="${22 + (i * 3) % 6}" r=".8" fill="#2A221D"/>`).join('')),
    toi: () => sh(13) + `<path d="M24 10Q36 14 36 27Q35 38 24 38Q13 38 12 27Q12 14 24 10Z" fill="#F3ECDD"/><path d="M24 10Q19 20 20 38M24 10Q29 20 28 38M24 10Q15 18 15 32M24 10Q33 18 33 32" stroke="#DDD1BB" stroke-width=".9" fill="none"/><path d="M24 10L24 6" stroke="#C8B48E" stroke-width="1.6" stroke-linecap="round"/>`,
    hanh_la: () => sh() + [0, 1, 2].map(i => `<path d="M${8 + i * 3} ${30 + i * 2}H${26 + i * 2}" stroke="#F4F1E6" stroke-width="3.2" stroke-linecap="round"/><path d="M${26 + i * 2} ${30 + i * 2}L${41} ${14 + i * 6}" stroke="#5AA145" stroke-width="2.6" stroke-linecap="round"/>`).join(''),
    sa: () => sh() + [0, 1, 2].map(i => `<path d="M${8} ${20 + i * 5}L${40} ${16 + i * 6}" stroke="${i % 2 ? '#E2D790' : '#ECE3A8'}" stroke-width="3.6" stroke-linecap="round"/><path d="M${30} ${17 + i * 6}L${40} ${16 + i * 6}" stroke="#9BBE6A" stroke-width="3.6" stroke-linecap="round"/>`).join(''),
    gung: () => sh() + `<path d="M8 28Q8 20 15 20Q17 13 23 15Q27 11 31 16Q39 15 40 23Q41 31 32 31Q27 36 20 33Q10 35 8 28Z" fill="#D8AE66"/><path d="M14 26Q22 24 33 26" stroke="#BF9248" stroke-width=".9" fill="none"/>`
  };

  /* ---------- Xuất ---------- */
  const cache = {};
  const wrap = (vb, defs, body) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb}">${defs ? `<defs>${defs}</defs>` : ''}${body}</svg>`;
  function uri(svg) { return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg.replace(/\s{2,}/g, ' ')); }
  function dishSrc(id) {
    const k = 'd:' + id;
    if (!cache[k]) { const d = D.DISH[id]; const b = dishBody(d); cache[k] = uri(wrap('0 0 120 120', b.defs, b.out)); }
    return cache[k];
  }
  function ingSrc(id) {
    const k = 'i:' + id;
    if (!cache[k]) cache[k] = uri(wrap('0 0 48 48', '', ICON[id] ? ICON[id]() : `<circle cx="24" cy="24" r="12" fill="#D8D2C6"/>`));
    return cache[k];
  }
  /* Ưu tiên ảnh chụp thật (Wikimedia Commons, xem photos.js); thiếu ảnh hoặc ảnh lỗi thì dùng hình vẽ SVG ở trên */
  const PH = global.BD_PHOTOS || { d: {}, i: {} };
  const img = (kind, id, cls, alt) => {
    const p = PH[kind][id];
    const svg = kind === 'd' ? dishSrc : ingSrc;
    return p ? `<img class="${cls} photo" src="${p.f}" data-fb="${kind}:${id}" alt="${alt}" loading="lazy" decoding="async">`
      : `<img class="${cls}" src="${svg(id)}" alt="${alt}" loading="lazy" decoding="async">`;
  };
  // alt rỗng khi tên đã hiện ngay cạnh ảnh
  const dish = (id, cls = 'art', alt = '') => img('d', id, cls, alt);
  const ing = (id, cls = 'ico', alt = '') => img('i', id, cls, alt);
  const credit = (kind, id) => PH[kind][id] || null;
  document.addEventListener('error', e => {
    const t = e.target;
    if (!t || t.tagName !== 'IMG' || !t.dataset.fb || t.dataset.fbDone) return;
    const [k, id] = t.dataset.fb.split(':');
    t.dataset.fbDone = '1'; t.classList.remove('photo');
    t.src = k === 'd' ? dishSrc(id) : ingSrc(id);
  }, true);

  global.BD_ART = { dish, ing, dishSrc, ingSrc, credit, photos: PH, hasIcon: id => !!ICON[id] };
})(window);
