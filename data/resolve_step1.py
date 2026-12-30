import json, gzip, collections, sys, difflib, re
BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'
sys.path.insert(0, f'{BASE}/data/rcd')
from engine import resolve

pca = json.load(open(f'{BASE}/data/pca-code.json'))
VOL2PROV = {
    '上海': '上海市', '云南1': '云南省', '云南2': '云南省', '北京': '北京市', '吉林': '吉林省',
    '四川1': '四川省', '四川2': '四川省', '天津': '天津市', '宁夏': '宁夏回族自治区', '安徽': '安徽省',
    '山东': '山东省', '山西': '山西省', '广东': '广东省', '广西': '广西壮族自治区', '新疆1': '新疆维吾尔自治区',
    '新疆2': '新疆维吾尔自治区', '江苏': '江苏省', '江西': '江西省', '河北': '河北省', '河南': '河南省',
    '浙江': '浙江省', '海南': '海南省', '湖北': '湖北省', '湖南': '湖南省', '甘肃': '甘肃省', '福建': '福建省',
    '西藏': '西藏自治区', '贵州': '贵州省', '辽宁': '辽宁省', '陕西': '陕西省', '青海': '青海省',
}
prov_counties = collections.defaultdict(set)
county_city = {}
city_set = collections.defaultdict(set)
for p in pca:
    for c in p.get('children') or []:
        city_set[p['name']].add(c['name'])
        for a in c.get('children') or []:
            prov_counties[p['name']].add(a['name'])
            county_city[(p['name'], a['name'])] = c['name']

d = json.load(gzip.open(f'{BASE}/stories_places.json.gz'))
cnt = collections.Counter(); vol_of = {}
for r in d:
    for e in r['evidence']:
        if e['type'] == '标题括号':
            cnt[e['place']] += 1
            vol_of.setdefault(e['place'], r['vol'])

out = []
for name, n in cnt.most_common():
    prov = VOL2PROV[vol_of[name]]
    rec = {'orig': name, 'n': n, 'vol': vol_of[name], 'prov': prov,
           'city': None, 'county': None, 'canon': None, 'method': None, 'note': ''}
    if (prov, name) in county_city:
        rec.update(city=county_city[(prov, name)], county=name, canon=name, method='现行县级')
    elif name in city_set[prov]:
        rec.update(city=name, canon=name, method='现行地级市')
    else:
        stemmed = sorted(x for x in prov_counties[prov] if x.startswith(name[:2]))
        if len(stemmed) == 1:
            rec.update(county=stemmed[0], city=county_city[(prov, stemmed[0])], canon=stemmed[0], method='简称补全')
        else:
            r = resolve(name)
            if r['status'] == 'resolve':
                parts = r['result'].split('-')
                if parts[0] == prov:
                    rec.update(method='区划沿革', canon=parts[-1])
                    rec['city'] = parts[-2] if len(parts) > 2 else None
                    rec['county'] = parts[-1] if len(parts) > 2 or parts[-1].endswith(('区', '县', '市')) else None
                    rec['note'] = r['note']
                elif parts[0] != prov:
                    rec['note'] = f"resolve跨省:{r['result']}"
            elif r['status'] == 'ambiguous':
                cands = r['result'] if isinstance(r['result'], list) else []
                same = [c for c in cands if c.startswith(prov)]
                if len(same) == 1:
                    parts = same[0].split('-')
                    rec.update(method='同名择一(按卷省)', canon=parts[-1], note=same[0])
                else:
                    rec['note'] = f"ambiguous:{cands[:3]}"
            elif r['status'] == 'special':
                rec.update(method='区划沿革', canon=r['result'].split('-')[-1], note=r['note'])
    out.append(rec)

st = collections.Counter(r['method'] for r in out)
print(st.most_common())
print('resolved', sum(r['n'] for r in out if r['method']), '/', sum(cnt.values()))
un = [r for r in out if not r['method']]
print('unresolved names', len(un), 'count', sum(r['n'] for r in un))
for r in un[:60]: print('  ', r['orig'], r['n'], r['prov'], r['note'][:60])
json.dump(out, open(f'{BASE}/data/correction_stage1.json', 'w'), ensure_ascii=False, indent=1)
