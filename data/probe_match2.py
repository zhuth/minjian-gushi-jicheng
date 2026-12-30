import json, gzip, collections, difflib

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'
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
county_info = {}          # (prov, county) -> city
city_info = {}            # (prov, city) -> None
for p in pca:
    for c in p.get('children') or []:
        city_info[(p['name'], c['name'])] = True
        for a in c.get('children') or []:
            prov_counties[p['name']].add(a['name'])
            county_info[(p['name'], a['name'])] = c['name']

d = json.load(gzip.open(f'{BASE}/stories_places.json.gz'))
c = collections.Counter()
vol_of = {}
for r in d:
    for e in r['evidence']:
        if e['type'] == '标题括号':
            c[e['place']] += 1
            vol_of.setdefault(e['place'], r['vol'])
print('distinct', len(c))

exact_c, exact_city, stem, none = [], [], [], []
for name, n in c.most_common():
    prov = VOL2PROV[vol_of[name]]
    if (prov, name) in county_info:
        exact_c.append((name, n)); continue
    if (prov, name) in city_info:
        exact_city.append((name, n)); continue
    # 同名县在任何省？
    if name in set().union(*prov_counties.values()):
        exact_c.append((name, n, 'otherprov')); continue
    stemmed = [x for x in prov_counties[prov] if x[:2] == name[:2]]
    if stemmed:
        stem.append((name, n, stemmed[:3])); continue
    none.append((name, n))

print('县级精确', len(exact_c), sum(x[1] for x in exact_c))
print('地级市精确', len(exact_city), sum(x[1] for x in exact_city))
print('同词干', len(stem), sum(x[1] for x in stem))
print('无匹配', len(none), sum(x[1] for x in none))
print('\n-- 无匹配 top80')
for s in none[:80]: print(s, VOL2PROV[vol_of[s[0]]])
json.dump({'exact_c': exact_c, 'exact_city': exact_city, 'stem': stem, 'none': none},
          open(f'{BASE}/data/match_pass2.json', 'w'), ensure_ascii=False, indent=1)
