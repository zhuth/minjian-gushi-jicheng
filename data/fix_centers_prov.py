import json, os, collections

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名/data'
pca = json.load(open(f'{BASE}/pca-code.json'))
GEO = f'{BASE}/geo'


def load(adcode):
    fn = f'{GEO}/{adcode}.json'
    if not os.path.exists(fn):
        return None
    try:
        return json.load(open(fn))
    except Exception:
        return None


def center(f):
    pr = f['properties']
    return pr.get('center') or pr.get('centroid')


scoped = {}
for p in pca:
    prov = p['name']
    pcode = p['code'][:2] + '0000'
    d = load(pcode)
    if not d:
        print('NO PROV FILE', prov, pcode); continue
    feats = d.get('features', [])
    if feats and (feats[0]['properties'].get('level') == 'district'):
        # 直辖市：省文件直接是区
        for f in feats:
            c = center(f)
            if c:
                scoped[f'{prov}||{f["properties"]["name"]}'] = c
        continue
    for f in feats:                      # 地级市 / 自治州 / 省直辖县级市
        c = center(f)
        nm = f['properties']['name']
        if c:
            scoped[f'{prov}||{nm}'] = c
        ad = f['properties'].get('adcode')
        if ad:
            d2 = load(ad)
            if d2 and d2.get('features'):
                for g in d2['features']:
                    c2 = center(g)
                    if c2:
                        scoped[f'{prov}||{g["properties"]["name"]}'] = c2

json.dump(scoped, open(f'{BASE}/all_centers_prov.json', 'w'), ensure_ascii=False)
print('scoped', len(scoped))
for nm, provs in [('宝山区', ['上海市', '黑龙江省']), ('河东区', ['天津市', '山东省']),
                  ('朝阳区', ['北京市', '吉林省']), ('通州区', ['北京市', '江苏省']),
                  ('普陀区', ['上海市', '浙江省']), ('和平区', ['天津市', '辽宁省']),
                  ('长安区', ['陕西省', '河北省']), ('永定区', ['福建省', '湖南省'])]:
    print(nm, {p: scoped.get(f'{p}||{nm}') for p in provs})
