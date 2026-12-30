import json, gzip, collections, csv, os
BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'

# 用 pca 校正 city 字段（直辖市归「市辖区」；地级市名自身作 city）
pca = json.load(open(f'{BASE}/data/pca-code.json'))
_c2city, _cities = {}, {}
for _p in pca:
    _s = set()
    for _c in _p.get('children') or []:
        _s.add(_c['name'])
        for _a in _c.get('children') or []:
            _c2city[(_p['name'], _a['name'])] = _c['name']
    _cities[_p['name']] = _s


def fix_city(prov, canon, city):
    if (prov, canon) in _c2city:
        c = _c2city[(prov, canon)]
        return '市辖区' if prov in ('北京市', '天津市', '上海市', '重庆市') else c
    if canon in _cities.get(prov, set()):
        return canon
    return city or ''

rows = json.load(open(f'{BASE}/data/correction_table.json'))

# 3) 细化「简称补全」标签：县→区/市 的归「区划沿革(撤县设区/市)」
for r in rows:
    if r['method'] == '简称补全' and r['canon']:
        so, sc = r['orig'][-1], r['canon'][-1]
        if so == '县' and sc in ('区', '市'):
            r['method'] = '区划沿革(撤县设区/市)'
        elif so == '县' and sc == '县':
            r['method'] = '简称补全(自治县全称)'
        elif so in ('市', '区') and sc in ('区', '市'):
            r['method'] = '区划沿革'

json.dump(rows, open(f'{BASE}/data/correction_table.json', 'w'), ensure_ascii=False, indent=1)

# ---- 1. 地名修正表 ----
with open(f'{BASE}/地名修正表.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['原记载（流传地区）', '出现次数', '卷', '原记省别', '更正后地名', '所属地市', '所属省',
                '修正类型', '备注'])
    for r in sorted(rows, key=lambda x: -x['n']):
        w.writerow([r['orig'], r['n'], r['vol'], r['prov'], r['canon'], r.get('city') or '',
                    r['prov'], r['method'], r.get('note') or ''])

# ---- 2. 逐篇（标题括号口径）----
d = json.load(gzip.open(f'{BASE}/stories_places.json.gz'))
idx = {r['orig']: r for r in rows}
out = []
for s in d:
    evs = [e for e in s['evidence'] if e['type'] == '标题括号']
    if not evs:
        continue
    e = evs[0]
    r = idx.get(e['place'])
    out.append({
        'uid': s['uid'], 'vol': s['vol'], 'title': s['title'] or '', 'pagenum': s['pagenum'] or '',
        'orig': e['place'], 'canon': r['canon'] if r else e['place'],
        'city': fix_city((r or {}).get('prov') or '', r['canon'] if r else e['place'], (r or {}).get('city') or ''),
        'prov': (r or {}).get('prov') or '',
        'method': (r or {}).get('method') or '未匹配',
    })
with open(f'{BASE}/逐篇_流传地区地名.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['编号', '卷', '篇名', '印刷页', '原记载', '更正地名', '地市', '省', '修正类型'])
    for o in out:
        w.writerow([o['uid'], o['vol'], o['title'], o['pagenum'], o['orig'], o['canon'],
                    o['city'], o['prov'], o['method']])
json.dump(out, open(f'{BASE}/data/stories_liu.json', 'w'), ensure_ascii=False)

# ---- 3. 统计 ----
prov_c = collections.Counter(o['prov'] for o in out)
city_c = collections.Counter((o['prov'], o['city']) for o in out if o['city'])
county_c = collections.Counter((o['prov'], o['city'], o['canon']) for o in out if o['canon'])
print('逐篇', len(out), '省', len(prov_c), '地市', len(city_c), '县级', len(county_c))
print(prov_c.most_common(12))
print(city_c.most_common(10))
print(county_c.most_common(10))
stats = {
    'total': len(out),
    'by_prov': [{'name': k, 'n': v} for k, v in prov_c.most_common()],
    'by_city': [{'prov': k[0], 'city': k[1], 'n': v} for k, v in city_c.most_common()],
    'by_county': [{'prov': k[0], 'city': k[1], 'county': k[2], 'n': v} for k, v in county_c.most_common()],
}
json.dump(stats, open(f'{BASE}/data/stats_liu.json', 'w'), ensure_ascii=False, indent=1)

# ---- 3b. 统计 CSV ----
with open(f'{BASE}/统计_按省.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f); w.writerow(['省', '篇数'])
    for x in stats['by_prov']: w.writerow([x['name'], x['n']])
with open(f'{BASE}/统计_按地市.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f); w.writerow(['省', '地市', '篇数'])
    for x in stats['by_city']: w.writerow([x['prov'], x['city'], x['n']])
with open(f'{BASE}/统计_按县级.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f); w.writerow(['省', '地市', '县级单元', '篇数'])
    for x in stats['by_county']: w.writerow([x['prov'], x['city'], x['county'], x['n']])
