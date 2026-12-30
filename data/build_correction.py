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
county_city, city_prov, city_code, county_code = {}, {}, {}, {}
prov_code = {}
for p in pca:
    prov_code[p['name']] = p['code']
    for c in p.get('children') or []:
        city_prov[c['name']] = p['name']
        city_code[c['name']] = c['code']
        for a in c.get('children') or []:
            prov_counties[p['name']].add(a['name'])
            county_city[(p['name'], a['name'])] = c['name']
            county_code[(p['name'], a['name'])] = a['code']

d = json.load(gzip.open(f'{BASE}/stories_places.json.gz'))
cnt = collections.Counter(); vol_of = collections.defaultdict(set)
for r in d:
    for e in r['evidence']:
        if e['type'] == '标题括号':
            cnt[e['place']] += 1
            vol_of[e['place']].add(r['vol'])

rows = []
for name, n in cnt.most_common():
    vols = sorted(vol_of[name])
    prov = VOL2PROV[vols[0]]
    rec = {'orig': name, 'n': n, 'vol': vols[0], 'prov': prov, 'city': None, 'county': None,
           'canon': None, 'method': None, 'note': ''}
    if (prov, name) in county_city:
        rec.update(city=county_city[(prov, name)], county=name, canon=name, method='现行县级')
    elif name in city_code and city_prov.get(name) == prov:
        rec.update(city=name, canon=name, method='现行地级市')
    else:
        stemmed = sorted(x for x in prov_counties[prov] if x.startswith(name[:2]))
        if len(stemmed) == 1:
            rec.update(county=stemmed[0], city=county_city[(prov, stemmed[0])], canon=stemmed[0], method='简称补全')
        else:
            r = resolve(name)
            if r['status'] == 'resolve':
                parts = r['result'].replace('(省直辖县级市)', '').split('-')
                sameprov = parts[0] == prov
                rec.update(method='区划沿革' if sameprov else '区划沿革(跨省调整)', note=r['result'])
                rec['canon'] = parts[-1]
                if len(parts) >= 3:
                    rec['city'] = parts[1]
                    rec['county'] = parts[2]
                elif len(parts) == 2:
                    rec['city'] = parts[1]
                    rec['county'] = parts[1]
                rec['prov'] = parts[0]
            elif r['status'] == 'ambiguous':
                cands = r['result'] if isinstance(r['result'], list) else []
                same = [c for c in cands if c.startswith(prov)]
                pick = same if len(same) == 1 else None
                if pick:
                    parts = pick[0].split('-')
                    rec.update(method='同名择一(按卷省)', canon=parts[-1], note=pick[0])
                    rec['prov'] = parts[0]
                    if len(parts) >= 3:
                        rec['city'] = parts[1]; rec['county'] = parts[2]
                else:
                    rec['note'] = 'ambiguous:' + ','.join(cands[:3])
            elif r['status'] == 'special':
                rec.update(method='区划沿革', canon=r['result'].split('-')[-1], note=r['note'])
            else:
                # OCR 模糊：同省县级名 / 地级市名
                pool = list(prov_counties[prov]) + list(city_code)
                cand = difflib.get_close_matches(name, pool, n=3, cutoff=0.55)
                if cand:
                    best = difflib.SequenceMatcher(None, name, cand[0]).ratio()
                    rec['note'] = f'OCR候选:{cand[:3]}'
                    rec['ocr_cands'] = cand[:3]
                    rec['ocr_best'] = best
    rows.append(rec)

st = collections.Counter(r['method'] for r in rows)
print(st.most_common())
print('unresolved', sum(1 for r in rows if not r['method']), 'count', sum(r['n'] for r in rows if not r['method']))
un = [r for r in rows if not r['method']]
for r in un[:80]:
    print(f"  {r['orig']:12s} {r['n']:3d} {r['prov']:6s} {r.get('note','')[:60]}")
json.dump(rows, open(f'{BASE}/data/correction_stage2.json', 'w'), ensure_ascii=False, indent=1)
