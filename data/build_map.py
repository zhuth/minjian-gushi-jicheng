import json, gzip, collections, os

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'
D = f'{BASE}/data'

# ---- 省级边界（简化到 2 位小数）----
geo = json.load(open(f'{D}/100000_full.json'))
GEO_RAW = json.loads(json.dumps(geo))     # 校验用未简化边界


def roundcoords(o, nd=2):
    if isinstance(o, list):
        if o and isinstance(o[0], (int, float)):
            return [round(x, nd) for x in o]
        return [roundcoords(x, nd) for x in o]
    if isinstance(o, dict):
        return {k: roundcoords(v, nd) for k, v in o.items()}
    return o


for f in geo['features']:
    f['geometry']['coordinates'] = roundcoords(f['geometry']['coordinates'], 2)
geo['features'] = [f for f in geo['features'] if f['properties'].get('name') not in ('南海诸岛',)]
# 保留南海诸岛也可，但去掉以减少体积；改为保留注记

st = json.load(open(f'{D}/stats_liu.json'))
scoped = json.load(open(f'{D}/all_centers_prov.json'))   # "省||名称" -> 中心点（省内解析，避免跨省同名串位）
centers = json.load(open(f'{D}/all_centers.json'))       # 仅作兜底
stories = json.load(open(f'{D}/stories_liu.json'))

# 补充少量 map 中心点
centers.setdefault('重庆市', [106.5516, 29.563])
centers['米林市'] = centers.get('米林县', [94.213, 29.216])
scoped.setdefault('重庆市||重庆市', [106.5516, 29.563])
scoped.setdefault('西藏自治区||米林市', centers.get('米林县', [94.213, 29.216]))


# ---- 点在省内校验（射线法）----
def _in_ring(x, y, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def in_feature(x, y, feat):
    geom = feat['geometry']
    if geom['type'] == 'Polygon':
        polys = [geom['coordinates']]
    else:
        polys = geom['coordinates']
    for poly in polys:
        if _in_ring(x, y, poly[0]):          # 只看外环
            return True
    return False


def in_province(x, y, provname):
    for f in GEO_RAW['features']:
        if f['properties'].get('name') == provname:
            return in_feature(x, y, f)
    return True                              # 边界数据缺该省时不做否决

# ---- 每县示例篇名（最多 3 条）----
ex = collections.defaultdict(list)
for s in stories:
    k = (s['prov'], s['canon'])
    if len(ex[k]) < 3 and s['title']:
        ex[k].append(s['title'][:18])

counties, dropped, outside = [], [], []
for c in st['by_county']:
    key = f"{c['prov']}||{c['county']}"
    pt = scoped.get(key) or centers.get(c['county'])
    if not pt:
        dropped.append((c['prov'], c['county'], 'no-center'))
        continue
    if not in_province(pt[0], pt[1], c['prov']):
        outside.append((c['prov'], c['county'], c['n'], pt))
        continue
    counties.append({
        'n': c['county'], 'p': c['prov'], 'c': c['city'], 'v': c['n'],
        'x': pt[0], 'y': pt[1], 'e': ex.get((c['prov'], c['county']), []),
    })
provs = [{'name': p['name'], 'v': p['n']} for p in st['by_prov']]
print('provinces', len(provs), 'counties with points', len(counties))
print('dropped(no center)', len(dropped), 'outside-province dropped', len(outside), outside[:10])

data = {
    'total': st['total'], 'vols': 31,
    'provinces': provs,
    'counties': counties,
    'stats': {
        'counties': len(st['by_county']), 'cities': len(st['by_city']),
    },
}

# ---- 生成 HTML ----
echarts_js = open(f'{D}/echarts.min.js', encoding='utf-8').read()

html = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>中国民间故事集成 · 流传地区分布</title>
<style>
  * { box-sizing: border-box; }
  body { margin:0; font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif;
         color:#1c2024; background:#f5f6f7; }
  .wrap { max-width: 1400px; margin: 0 auto; padding: 18px 20px 40px; }
  header h1 { font-size: 20px; margin: 0 0 4px; font-weight: 650; letter-spacing:.3px; }
  header p { margin: 0; color:#5c6670; font-size: 13px; }
  .kpis { display:flex; gap: 12px; flex-wrap: wrap; margin: 14px 0 10px; }
  .kpi { background:#fff; border:1px solid #e3e6e9; border-radius:8px; padding:8px 14px; min-width:110px; }
  .kpi b { display:block; font-size:20px; font-weight:650; }
  .kpi span { font-size:12px; color:#6b747d; }
  .bar { display:flex; gap:8px; align-items:center; margin: 10px 0 12px; flex-wrap: wrap; }
  .seg { display:inline-flex; border:1px solid #d9dde1; border-radius:6px; overflow:hidden; background:#fff; }
  .seg button { border:0; background:#fff; padding:7px 14px; font-size:13px; cursor:pointer; color:#3a424a; }
  .seg button.on { background:#2b6cb0; color:#fff; }
  input[type=search] { padding:7px 10px; border:1px solid #d9dde1; border-radius:6px; font-size:13px; width:200px; }
  select { padding:7px 8px; border:1px solid #d9dde1; border-radius:6px; font-size:13px; background:#fff; }
  .main { display:flex; gap:14px; align-items:flex-start; }
  #map { flex:1 1 auto; height: 620px; background:#fff; border:1px solid #e3e6e9; border-radius:8px; }
  .side { width: 330px; flex:0 0 330px; background:#fff; border:1px solid #e3e6e9; border-radius:8px;
          max-height:620px; overflow:auto; }
  .side h3 { position:sticky; top:0; background:#fff; margin:0; padding:10px 12px; font-size:13px;
             border-bottom:1px solid #eceef0; font-weight:600; display:flex; justify-content:space-between; }
  .side h3 span { color:#8a929a; font-weight:400; }
  .row { display:flex; justify-content:space-between; gap:8px; padding:6px 12px; font-size:13px;
         border-bottom:1px solid #f3f4f5; cursor:pointer; }
  .row:hover { background:#f2f7fc; }
  .row .nm { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .row .sub { color:#8a929a; font-size:11px; }
  .row .v { font-variant-numeric: tabular-nums; color:#2b6cb0; font-weight:600; }
  .note { color:#7a838c; font-size:12px; margin-top:10px; line-height:1.6; }
  @media (max-width: 900px) { .main { flex-direction: column; } .side { width:100%; flex:auto; max-height:320px; } #map { width:100%; height:420px; } }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>《中国民间故事集成》流传地区分布</h1>
    <p>31 卷 · 按篇名括号所记「流传地区」口径 · 已做 OCR 误字与撤县设区/更名校正</p>
  </header>
  <div class="kpis" id="kpis"></div>
  <div class="bar">
    <div class="seg" id="mode">
      <button data-m="prov" class="on">省级着色</button>
      <button data-m="county">县级气泡</button>
    </div>
    <input type="search" id="q" placeholder="搜索县名 / 地市 / 省">
    <select id="provsel"><option value="">全部省份</option></select>
  </div>
  <div class="main">
    <div id="map"></div>
    <div class="side">
      <h3 id="sideTitle">排行 <span id="sideHint"></span></h3>
      <div id="list"></div>
    </div>
  </div>
  <div class="note" id="note"></div>
</div>
<script>__ECHARTS__</script>
<script>
const GEO = __GEO__;
const DATA = __DATA__;
const PROV_C = DATA.provinces, COUNTY = DATA.counties;

/* ---------- KPI ---------- */
const kpis = [
  ['31', '卷'],
  [DATA.total.toLocaleString(), '篇（有流传地区）'],
  [DATA.stats.counties.toLocaleString(), '县级单元'],
  [DATA.stats.cities.toLocaleString(), '地市'],
];
document.getElementById('kpis').innerHTML = kpis.map(k => `<div class="kpi"><b>${k[0]}</b><span>${k[1]}</span></div>`).join('');

/* ---------- 地图 ---------- */
const chart = echarts.init(document.getElementById('map'));
echarts.registerMap('china', GEO);
const provMap = new Map(PROV_C.map(p => [p.name, p.v]));
let mode = 'prov', curProv = '', q = '';

const palette = ['#eef4fa', '#cfe0f0', '#a3c4de', '#6f9fc4', '#3b77a3', '#1f4f78'];

function provSeries() {
  const values = GEO.features.map(f => {
    const nm = f.properties.name;
    return { name: nm, value: provMap.get(nm) || 0 };
  });
  return {
    type: 'map', map: 'china', roam: true, zoom: 1.18, center: [104, 36],
    itemStyle: { areaColor: '#f2f4f6', borderColor: '#cfd5db', borderWidth: 0.6 },
    emphasis: { itemStyle: { areaColor: '#ffd166' }, label: { show: true, color: '#222' } },
    label: { show: false },
    data: values,
    selectedMode: 'single'
  };
}

function countySeries() {
  return {
    type: 'scatter', coordinateSystem: 'geo', geoIndex: 0,
    data: COUNTY.map(c => ({ name: c.n, value: [c.x, c.y, c.v], prov: c.p, city: c.c, ex: c.e })),
    symbolSize: d => Math.max(4, Math.min(26, 3 + Math.sqrt(d[2]) * 2.2)),
    itemStyle: { color: 'rgba(43,108,176,.62)', borderColor: 'rgba(255,255,255,.7)', borderWidth: .6 },
    emphasis: { itemStyle: { color: '#e07a3f' }, scale: 1.4 },
  };
}

function option() {
  return {
    backgroundColor: '#fff',
    tooltip: {
      trigger: 'item', confine: true,
      formatter: p => {
        if (p.seriesType === 'map') {
          const nm = p.name; const v = provMap.get(nm) || 0;
          return `<b>${nm}</b><br/>故事 ${v} 篇`;
        }
        const d = p.data;
        const ex = (d.ex || []).map(t => `· ${t}`).join('<br/>');
        return `<b>${d.name}</b>（${d.prov}${d.city && d.city !== d.name ? ' · ' + d.city : ''}）<br/>故事 <b>${d.value[2]}</b> 篇` + (ex ? `<br/><span style="color:#666">${ex}</span>` : '');
      }
    },
    geo: mode === 'county' ? {
      map: 'china', roam: true, zoom: 1.18, center: [104, 36],
      itemStyle: { areaColor: '#f4f6f8', borderColor: '#d5dade', borderWidth: .6 },
      emphasis: { itemStyle: { areaColor: '#e6eef6' }, label: { show: false } },
      silent: false
    } : undefined,
    visualMap: mode === 'prov' ? {
      min: 0, max: Math.max(...PROV_C.map(p => p.v)), left: 16, bottom: 20,
      text: ['多', '少'], calculable: true, inRange: { color: palette },
      textStyle: { fontSize: 11, color: '#5c6670' }
    } : undefined,
    series: mode === 'prov' ? [provSeries()] : [countySeries()],
  };
}
chart.setOption(option());

/* ---------- 侧栏 ---------- */
const listEl = document.getElementById('list');
const titleEl = document.getElementById('sideTitle');
const provSel = document.getElementById('provsel');
PROV_C.forEach(p => {
  const o = document.createElement('option'); o.value = p.name; o.textContent = `${p.name}（${p.v}）`; provSel.appendChild(o);
});

function renderList() {
  let rows = [];
  let head = '县级排行', hint = '';
  if (q) {
    const qq = q.trim();
    rows = COUNTY.filter(c => c.n.includes(qq) || c.c.includes(qq) || c.p.includes(qq))
                 .sort((a, b) => b.v - a.v).slice(0, 200)
                 .map(c => ({ nm: c.n, sub: c.p + (c.c && c.c !== c.n ? ' · ' + c.c : ''), v: c.v, c }));
    head = `搜索「${qq}」`; hint = rows.length + ' 条';
  } else if (curProv) {
    rows = COUNTY.filter(c => c.p === curProv).sort((a, b) => b.v - a.v).map(c => ({ nm: c.n, sub: c.c, v: c.v, c }));
    head = curProv; hint = rows.length + ' 县';
  } else {
    rows = COUNTY.slice().sort((a, b) => b.v - a.v).slice(0, 80).map(c => ({ nm: c.n, sub: c.p + (c.c && c.c !== c.n ? ' · ' + c.c : ''), v: c.v, c }));
    hint = '前 80';
  }
  titleEl.innerHTML = head + ` <span>${hint}</span>`;
  listEl.innerHTML = rows.map(r => `<div class="row" data-n="${r.nm}"><div><div class="nm">${r.nm}</div><div class="sub">${r.sub}</div></div><div class="v">${r.v}</div></div>`).join('');
  [...listEl.querySelectorAll('.row')].forEach(el => el.onclick = () => focusCounty(el.dataset.n));
}

function focusCounty(nm) {
  const c = COUNTY.find(x => x.n === nm);
  if (!c) return;
  if (mode === 'prov') { setMode('county'); }
  chart.setOption({ geo: { center: [c.x, c.y], zoom: 8 } });
  chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: COUNTY.indexOf(c) });
}

function setMode(m) {
  mode = m;
  document.querySelectorAll('#mode button').forEach(b => b.classList.toggle('on', b.dataset.m === m));
  chart.clear(); chart.setOption(option());
}

document.querySelectorAll('#mode button').forEach(b => b.onclick = () => setMode(b.dataset.m));
provSel.onchange = () => { curProv = provSel.value; q = ''; document.getElementById('q').value = ''; renderList(); };
document.getElementById('q').oninput = e => { q = e.target.value; renderList(); };

chart.on('click', p => {
  if (p.seriesType === 'map') {
    curProv = (curProv === p.name) ? '' : p.name;
    provSel.value = curProv; q = ''; document.getElementById('q').value = '';
    renderList();
  } else if (p.data) {
    curProv = p.data.prov; provSel.value = curProv; renderList();
  }
});

renderList();
document.getElementById('note').innerHTML =
  '口径：取每篇标题括号内的「流传地区」（凡例规定），如「552.天鲤鱼（萧县）」。云南两卷标题只标族属（如「（彝族）」），故不在本图统计内。' +
  '地名已校正 OCR 误字（如 薪春县→蕲春县）与区划变更（如 上海县→闵行区、延庆县→延庆区），原记载与更正记载见《地名修正表.csv》。';
window.addEventListener('resize', () => chart.resize());
</script>
</body></html>'''

open(f'{D}/map_template.html', 'w', encoding='utf-8').write(html)
LINK = '<p style="margin:8px 0 0;font-size:13px"><a href="地图_流传地区分布_历史地名版.html" style="color:#2b6cb0">→ 历史地名版（只修 OCR 错字、不并区：黄浦区 92 / 南市区 39 / 卢湾区 24 分列）</a></p>\n  <div class="kpis" id="kpis"></div>'
html = html.replace('<div class="kpis" id="kpis"></div>', LINK)
html = html.replace('__ECHARTS__', echarts_js)
html = html.replace('__GEO__', json.dumps(geo, ensure_ascii=False, separators=(',', ':')))
html = html.replace('__DATA__', json.dumps(data, ensure_ascii=False, separators=(',', ':')))
out = f'{BASE}/地图_流传地区分布.html'
open(out, 'w', encoding='utf-8').write(html)
print('wrote', out, os.path.getsize(out) // 1024, 'KB')
