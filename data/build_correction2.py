import json, gzip, collections, sys, difflib, re, csv, os
BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'
sys.path.insert(0, f'{BASE}/data/rcd')
sys.path.insert(0, f'{BASE}/data')
from engine import resolve
from manual_map import MANUAL
from manual_map_extra import MANUAL_EXTRA, FUZZY_OVERRIDE
MANUAL = {**MANUAL, **MANUAL_EXTRA}

pca = json.load(open(f'{BASE}/data/pca-code.json'))
VOL2PROV = {
    '上海': '上海市', '云南1': '云南省', '云南2': '云南省', '北京': '北京市', '吉林': '吉林省',
    '四川1': '四川省', '四川2': '四川省', '天津': '天津市', '宁夏': '宁夏回族自治区', '安徽': '安徽省',
    '山东': '山东省', '山西': '山西省', '广东': '广东省', '广西': '广西壮族自治区', '新疆1': '新疆维吾尔自治区',
    '新疆2': '新疆维吾尔自治区', '江苏': '江苏省', '江西': '江西省', '河北': '河北省', '河南': '河南省',
    '浙江': '浙江省', '海南': '海南省', '湖北': '湖北省', '湖南': '湖南省', '甘肃': '甘肃省', '福建': '福建省',
    '西藏': '西藏自治区', '贵州': '贵州省', '辽宁': '辽宁省', '陕西': '陕西省', '青海': '青海省',
}
prov_code, prov_counties, county_city, city_code, city_prov = {}, collections.defaultdict(set), {}, {}, {}
for p in pca:
    prov_code[p['name']] = p['code']
    for c in p.get('children') or []:
        city_code[c['name']] = c['code']; city_prov[c['name']] = p['name']
        for a in c.get('children') or []:
            prov_counties[p['name']].add(a['name']); county_city[(p['name'], a['name'])] = c['name']
            county_city[('', a['name'])] = c['name']      # 全国同名兜底

prov_by_county = collections.defaultdict(set)
for (pr, cn) in list(county_city):
    if pr: prov_by_county[cn].add(pr)


def locate(county):
    """给今县级名 → (省, 市)"""
    if county in city_code:                     # 地级市本身
        return (city_prov[county], county)
    cs = prov_by_county.get(county)
    if cs and len(cs) == 1:
        pr = list(cs)[0]
        return (pr, county_city[(pr, county)])
    return (None, None)


d = json.load(gzip.open(f'{BASE}/stories_places.json.gz'))
cnt, vol_of = collections.Counter(), collections.defaultdict(set)
for r in d:
    for e in r['evidence']:
        if e['type'] == '标题括号':
            cnt[e['place']] += 1; vol_of[e['place']].add(r['vol'])

rows = []
for name, n in cnt.most_common():
    vols = sorted(vol_of[name]); prov0 = VOL2PROV[vols[0]]
    rec = {'orig': name, 'n': n, 'vol': vols[0], 'prov': prov0, 'city': None, 'county': None,
           'canon': None, 'method': None, 'note': ''}

    if name in MANUAL:
        tgt, note = MANUAL[name]
        pr, ct = locate(tgt)
        rec.update(canon=tgt, county=tgt, city=ct, prov=pr or prov0, method='人工校订', note=note)
    elif (prov0, name) in county_city:
        rec.update(city=county_city[(prov0, name)], county=name, canon=name, method='现行县级')
    elif name in city_code and city_prov.get(name) == prov0:
        rec.update(city=name, canon=name, method='现行地级市')
    else:
        stem = sorted(x for x in prov_counties[prov0] if x.startswith(name[:2]))
        if len(stem) == 1:
            rec.update(county=stem[0], city=county_city[(prov0, stem[0])], canon=stem[0], method='简称补全')
        else:
            r = resolve(name)
            if r['status'] == 'resolve':
                parts = r['result'].replace('(省直辖县级市)', '').split('-')
                rec['method'] = '区划沿革' if parts[0] == prov0 else '区划沿革(跨省调整)'
                rec['note'] = r['result']
                rec['prov'] = parts[0]; rec['canon'] = parts[-1]
                if len(parts) >= 3:
                    rec['city'], rec['county'] = parts[1], parts[2]
                else:
                    rec['city'] = rec['city'] or parts[-1]
                    rec['county'] = parts[-1]
            elif r['status'] == 'ambiguous':
                cands = r['result'] if isinstance(r['result'], list) else []
                same = [c for c in cands if c.startswith(prov0)]
                if len(same) == 1:
                    parts = same[0].split('-')
                    rec.update(method='同名择一(按卷省)', canon=parts[-1], note=same[0], prov=parts[0])
                    if len(parts) >= 3: rec['city'], rec['county'] = parts[1], parts[2]
                else:
                    rec['note'] = 'ambiguous:' + ','.join(cands[:3])
            elif r['status'] == 'special':
                rec.update(method='区划沿革', canon=r['result'].split('-')[-1], note=r['note'])
            else:
                pool = [x for x in prov_counties[prov0]] + [c for c in city_code if city_prov[c] == prov0]
                cand = difflib.get_close_matches(name, pool, n=2, cutoff=0.5)
                if cand:
                    rec['note'] = 'OCR候选:' + ','.join(cand)
                    rec['ocr_cands'] = cand
    rows.append(rec)

# 剩余未解决：高相似模糊（≥0.72）接受，其余保留原记载
for rec in rows:
    if not rec['method']:
        cands = rec.get('ocr_cands') or []
        if cands:
            best = cands[0]; ratio = difflib.SequenceMatcher(None, rec['orig'], best).ratio()
            if ratio >= 0.62 and (best in city_code or best in prov_by_county):
                pr, ct = locate(best)
                rec.update(canon=best, county=best, city=ct, prov=pr or rec['prov'],
                           method='OCR模糊校正', note=f'{rec["orig"]}≈{best} ({ratio:.2f})')
                continue
        rec.update(method='待核(保留原记载)', canon=rec['orig'])

for rec in rows:
    if rec['method'] == 'OCR模糊校正' and rec['orig'] in FUZZY_OVERRIDE:
        tgt = FUZZY_OVERRIDE[rec['orig']]
        if tgt is None:
            rec.update(method='待核(保留原记载)', canon=rec['orig'], county=None, city=None, note='模糊匹配不可靠，待核')
        else:
            pr, ct = locate(tgt)
            rec.update(method='人工校订', canon=tgt, county=tgt, city=ct, prov=pr or rec['prov'],
                       note=f'OCR 误字（原模糊匹配曾给 {rec["canon"]}）')

st = collections.Counter(r['method'] for r in rows)
print(st.most_common())
print('names', len(rows), 'resolved n', sum(r['n'] for r in rows if not r['method'].startswith('待核')))
for r in rows:
    if r['method'].startswith('待核'):
        print('  待核:', r['orig'], r['n'], r['prov'], r.get('ocr_cands', []))
json.dump(rows, open(f'{BASE}/data/correction_table.json', 'w'), ensure_ascii=False, indent=1)
