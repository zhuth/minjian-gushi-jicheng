import json, urllib.request, concurrent.futures, os, time

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名/data'
pca = json.load(open(f'{BASE}/pca-code.json'))
OUT = f'{BASE}/geo'
os.makedirs(OUT, exist_ok=True)
HDR = {'User-Agent': 'Mozilla/5.0'}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            time.sleep(1 + i)
    return None


centers = {}

def do_province(p):
    code = p['code'][:2] + '0000'
    d = get(f'https://geo.datav.aliyun.com/areas_v3/bound/{code}_full.json')
    res = {}
    if not d:
        return ('ERR', code, [])
    fs = d.get('features', [])
    levels = {f['properties'].get('level') for f in fs}
    if 'district' in levels:      # 直辖市：省文件直接是区县
        for f in fs:
            pr = f['properties']
            if pr.get('center'):
                res[pr['name']] = pr['center']
        return ('MUNI', code, res)
    cities = [(f['properties'].get('adcode'), f['properties'].get('name')) for f in fs]
    return ('PROV', code, cities)


def do_city(item):
    adcode, cname = item
    d = get(f'https://geo.datav.aliyun.com/areas_v3/bound/{adcode}_full.json')
    res = {}
    if not d:
        return (cname, res, None)
    for f in d.get('features', []):
        pr = f['properties']
        c = pr.get('center') or pr.get('centroid')
        if c:
            res[pr['name']] = c
    n = len(d.get('features', []))
    if n == 0:
        d2 = get(f'https://geo.datav.aliyun.com/areas_v3/bound/{adcode}.json')
        if d2:
            for f in d2.get('features', []):
                pr = f['properties']
                c = pr.get('center') or pr.get('centroid')
                if c:
                    res[pr['name']] = c
    return (cname, res, n)


prov_results = []
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
    for r in ex.map(do_province, pca):
        prov_results.append(r)

city_jobs = []
for kind, code, rest in prov_results:
    if kind == 'MUNI':
        centers.update(rest)
    elif kind == 'PROV':
        city_jobs += rest

print('muni/prov done, city jobs', len(city_jobs))
missing = []
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    for cname, res, n in ex.map(do_city, city_jobs):
        if n is None or not res:
            missing.append(cname)
        centers.update(res)

print('centers', len(centers), 'missing cities', len(missing), missing[:10])
json.dump(centers, open(f'{BASE}/county_centers.json', 'w'), ensure_ascii=False)
