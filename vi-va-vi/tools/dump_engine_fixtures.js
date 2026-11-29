// Chạy engine JS gốc với ngày cố định rồi lưu kết quả làm "đáp án chuẩn" cho bài test đối chiếu bản Python.
//   node tools/dump_engine_fixtures.js -> apps/planner/tests/fixtures/engine_parity.json
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.resolve(__dirname, '..');
const src = path.resolve(root, '..', 'src');

// Ngày cố định: 2026-11-15 00:00 giờ địa phương
const TODAY_ISO = '2026-11-15';
const FIXED = new Date(TODAY_ISO + 'T10:00:00').getTime();
class FixedDate extends Date {
  constructor(...a) { if (a.length === 0) super(FIXED); else super(...a); }
  static now() { return FIXED; }
}
const win = {};
const ctx = vm.createContext({ window: win, Date: FixedDate, Math, JSON, Object, Array, Number, String, Set, Map, Infinity, console });
vm.runInContext(fs.readFileSync(path.join(src, 'data.js'), 'utf8'), ctx);
vm.runInContext(fs.readFileSync(path.join(src, 'engine.js'), 'utf8'), ctx);
const D = win.BD_DATA, E = win.BD_ENGINE;
const DAY = E.DAY;
const today = E.startOfDay(FIXED);
const iso = t => { const d = new Date(t); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

const M = (name, sex, age, height, weight, activity, goal, extra) => Object.assign({ name, sex, age, height, weight, activity, goal, preg: false, breast: false, chronic: false, severe: false }, extra || {});
const BASE = {
  budget: 400000, days: 3, meals: 3, people: 2, snack: false, region: 'hcm', start: iso(today + DAY),
  members: [M('Vợ', 'nu', 30, 158, 60, 'nhe', 'lose'), M('Chồng', 'nam', 32, 168, 68, 'vua', 'lose')],
  allergies: ['haisan'], strict: false, style: 'man', prefs: {}, tolerance: 10000, useMarket: true
};
const sync = I => { I.people = I.members.length; I.goal = E.groupGoal(I.members); I.profile = I.members[0]; return I; };
const mk = over => sync(Object.assign(JSON.parse(JSON.stringify(BASE)), JSON.parse(JSON.stringify(over || {}))));

const fridge = [['gao', 2000, 10], ['trung_ga', 6, 3], ['dau_an', 800, 20], ['nuoc_mam', 400, 20], ['nuoc_tuong', 300, 20], ['duong', 500, 20],
  ['muoi', 400, 20], ['tieu', 30, 20], ['toi', 150, 5], ['hanh_la', 50, 1], ['ca_chua', 300, 2], ['bi_do', 600, 3]]
  .map(([ing, q, a], i) => ({ uid: 's' + i, ing, qty: q, added: iso(today - a * DAY), loc: E.defaultLoc(ing) }));
// tủ lạnh có đồ quá hạn và đồ ở ngăn đông
const fridge2 = fridge.concat([
  { uid: 'x1', ing: 'rau_muong', qty: 300, added: iso(today - 6 * DAY), loc: 'mat' },
  { uid: 'x2', ing: 'thit_xay', qty: 400, added: iso(today - 10 * DAY), loc: 'dong' },
  { uid: 'x3', ing: 'ca_basa', qty: 500, added: iso(today - 1 * DAY), loc: 'mat' },
  { uid: 'x4', ing: 'uc_ga', qty: 0, added: iso(today - 1 * DAY), loc: 'mat' }
]);

const SCEN = [
  { id: 'gd', input: mk(), fridge },
  { id: 'sv', input: mk({ budget: 300000, days: 7, meals: 2, allergies: [], members: [M('Minh', 'nam', 20, 170, 62, 'vua', 'normal')] }), fridge },
  { id: 'chay', input: mk({ budget: 350000, days: 5, meals: 3, snack: true, allergies: [], style: 'thuanchay', members: [M('Tuấn', 'nam', 22, 172, 52, 'vua', 'gain')] }), fridge },
  { id: 'thieu', input: mk({ budget: 150000, days: 5, meals: 3 }), fridge },
  { id: 'tuchoi', input: mk({ members: [M('Vợ', 'nu', 29, 157, 58, 'it', 'normal', { preg: true }), M('Chồng', 'nam', 31, 170, 66, 'nhe', 'normal')] }), fridge },
  { id: 'tuoi17', input: mk({ members: [M('Bé', 'nu', 17, 160, 50, 'nhe', 'normal')] }), fridge },
  { id: 'strict', input: mk({ strict: true, allergies: ['haisan', 'gluten', 'trung'], budget: 600000, days: 4 }), fridge: fridge2 },
  { id: 'prefs', input: mk({ budget: 500000, days: 4, prefs: { ga_kho_gung: 'like', canh_rau_ngot: 'like', thit_kho_trung: 'dislike', com_trang: 'like' }, region: 'hn', useMarket: false }), fridge: fridge2 },
  { id: 'chaytrung', input: mk({ budget: 450000, days: 3, style: 'chay', allergies: ['dau_nanh'], meals: 1, snack: true, members: [M('A', 'nu', 40, 155, 70, 'it', 'lose'), M('B', 'nam', 45, 170, 85, 'it', 'lose'), M('C', 'nam', 25, 175, 60, 'nhieu', 'gain')] }), fridge: [] },
  { id: 'sau_dn', input: mk({ budget: 800000, days: 7, meals: 3, snack: true, region: 'dn', members: [M('A', 'nu', 28, 160, 48, 'vua', 'gain'), M('B', 'nam', 50, 172, 80, 'nhe', 'lose'), M('C', 'nu', 33, 162, 55, 'nhe', 'normal')] }), fridge },
  { id: 'thieu_dam', input: mk({ style: 'thuanchay', allergies: ['dau_nanh', 'dau_phong', 'me', 'gluten'], budget: 400000 }), fridge },
  { id: 'singleman', input: mk({ days: 1, budget: 120000, members: [M('Lan', 'nu', 35, 160, 54, 'nhe', 'lose')], allergies: ['haisan', 'ca', 'trung', 'sua'] }), fridge: [] },
];

const slim = r => {
  if (!r) return null;
  const ev = e => e && ({
    totals: e.totals, nutAvg: e.nutAvg, distinct: e.distinct, byCat: e.byCat,
    shop: e.shop.map(s => ({ id: s.id, need: s.need, have: s.have, toBuy: s.toBuy, buy: s.buy, cost: s.cost, unit: s.unit, leftover: s.leftover, cat: s.cat })),
    fromFridge: e.fromFridge.map(s => s.id),
    days: e.days.map(d => ({ i: d.i, date: iso(d.date), cost: d.cost, n: d.n, meals: d.meals.map(m => ({ slot: m.slot, cost: m.cost, n: m.n, items: m.items.map(it => ({ d: it.d, s: it.s, role: it.role, cost: it.cost, free: it.free, n: it.n })) })) }))
  });
  const plan = p => p && ({ mode: p.mode, seed: p.seed, days: p.days.map(d => ({ i: d.i, meals: d.meals.map(m => ({ slot: m.slot, items: m.items.map(it => ({ d: it.d, s: it.s, role: it.role })) })) })) });
  return {
    blocked: r.blocked || null, T: r.T, portions: r.portions, snackPortions: r.snackPortions,
    fridgeItems: r.fridgeItems || null, fridgeValue: r.fridgeValue != null ? r.fridgeValue : null, urgentItems: r.urgentItems || null,
    allowedCount: r.allowedCount != null ? r.allowedCount : null, hiddenHits: r.hiddenHits != null ? r.hiddenHits : null,
    missing: r.missing, minTotal: Number.isFinite(r.minTotal) ? r.minTotal : null, minCash: Number.isFinite(r.minCash) ? r.minCash : null,
    feasible: r.feasible, tight: r.tight != null ? r.tight : null, tol: r.tol != null ? r.tol : null, retried: r.retried || false, fallbackMin: r.fallbackMin || false,
    planObj: plan(r.planObj), ev: ev(r.ev), minEval: ev(r.minEval)
  };
};

const out = { today: TODAY_ISO, scenarios: [] };
for (const sc of SCEN) {
  const seeds = sc.id === 'gd' ? [1, 2, 3, 7] : [1, 2];
  for (const seed of seeds) {
    const rep = E.run(sc.input, sc.fridge, seed);
    const rec = { id: sc.id, seed, input: sc.input, fridge: sc.fridge, report: slim(rep), actions: [] };
    // thử đổi món / chọn món tay trên các phương án có thực đơn
    if (rep.planObj && seed <= 2) {
      const acts = [];
      const nDays = rep.planObj.days.length;
      const tries = [[0, 0, 1], [0, 1, 0], [0, 1, 2], [nDays - 1, 0, 1], [0, 0, 1], [Math.min(1, nDays - 1), 0, 0]];
      tries.forEach(([di, mi, ii]) => {
        const day = rep.planObj.days[di]; if (!day || !day.meals[mi] || !day.meals[mi].items[ii]) return;
        const ok = E.swap(rep.ctx, rep.planObj, di, mi, ii);
        E.reevaluate(rep);
        acts.push({ op: 'swap', di, mi, ii, ok, plan: slim({ planObj: rep.planObj, ev: rep.ev, missing: [], feasible: true, T: rep.T }).planObj, purchase: rep.ev.totals.purchase, tried: [...rep.planObj.days[di].meals[mi].items[ii].tried] });
      });
      // chọn tay: món mặn đầu tiên được phép khác món hiện tại
      const day0 = rep.planObj.days[0];
      if (day0 && day0.meals[0]) {
        const mi = day0.meals.findIndex(m => m.items.some(x => x.role === 'man'));
        if (mi >= 0) {
          const ii = day0.meals[mi].items.findIndex(x => x.role === 'man');
          const cand = rep.ctx.F.allowed.man.map(d => d.id).filter(id => id !== day0.meals[mi].items[ii].d);
          const bad = D.DISHES.find(d => !rep.ctx.F.allowed[d.grp].includes(d));
          const r1 = cand.length ? E.setDish(rep.ctx, rep.planObj, 0, mi, ii, cand[cand.length - 1]) : null;
          const r2 = bad ? E.setDish(rep.ctx, rep.planObj, 0, mi, ii, bad.id) : null;
          E.reevaluate(rep);
          acts.push({ op: 'set', di: 0, mi, ii, dish: cand[cand.length - 1] || null, ok: r1, bad: bad ? bad.id : null, badOk: r2, plan: slim({ planObj: rep.planObj, ev: rep.ev, missing: [], feasible: true, T: rep.T }).planObj, purchase: rep.ev.totals.purchase });
        }
      }
      rec.actions = acts;
    }
    out.scenarios.push(rec);
  }
}
const dest = path.join(root, 'apps', 'planner', 'tests', 'fixtures');
fs.mkdirSync(dest, { recursive: true });
fs.writeFileSync(path.join(dest, 'engine_parity.json'), JSON.stringify(out), 'utf8');
console.log('scenarios', out.scenarios.length, 'bytes', fs.statSync(path.join(dest, 'engine_parity.json')).size);
console.log(out.scenarios.map(s => `${s.id}#${s.seed}:${s.report.blocked ? 'blocked' : s.report.feasible ? 'ok' : 'infeasible'}`).join(' '));
