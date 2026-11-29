// Xuất dữ liệu danh mục từ bản JS gốc (../src/data.js) sang JSON để nạp vào Django.
//   node tools/export_catalog.js            -> apps/catalog/seed/catalog.json
// Chỉ dùng khi cần nạp lại từ bản JS; bình thường Django đọc thẳng file JSON đã xuất.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.resolve(__dirname, '..');
const src = path.resolve(root, '..', 'src');
const win = {};
vm.runInNewContext(fs.readFileSync(path.join(src, 'data.js'), 'utf8'), { window: win });
const D = win.BD_DATA;

// Tỉ lệ hoa hồng GIẢ ĐỊNH để demo (tài liệu nêu khoảng 3% đến 8%); chợ truyền thống không có chương trình hoa hồng.
const COMMISSION = { a: 0.05, b: 0.04, c: 0.06, d: 0 };

const out = {
  suppliers: D.SUPPLIERS.map(s => ({ ...s, commission: COMMISSION[s.id] || 0 })),
  regions: D.REGIONS,
  cats: Object.entries(D.CATS).map(([id, label]) => ({ id, label })),
  storage: D.STORAGE,
  loc_label: D.LOC_LABEL,
  allergens: D.ALLERGENS,
  ing: Object.values(D.ING),
  dishes: D.DISHES,
  groups: D.GROUPS,
  activity: D.ACTIVITY,
  news: D.NEWS,
  posts: D.POSTS,
};
const dest = path.join(root, 'apps', 'catalog', 'seed');
fs.mkdirSync(dest, { recursive: true });
fs.writeFileSync(path.join(dest, 'catalog.json'), JSON.stringify(out, null, 1), 'utf8');
console.log('ing', out.ing.length, 'dishes', out.dishes.length, 'suppliers', out.suppliers.length, '->', path.join(dest, 'catalog.json'));
