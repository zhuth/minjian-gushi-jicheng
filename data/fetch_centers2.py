import json, urllib.request, concurrent.futures, os, time, random

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名/data'
pca = json.load(open(f'{BASE}/pca-code.json'))
OUT = f'{BASE}/geo'
os.makedirs(OUT, exist_ok=True)
HDR = {'User-Agent': 'Mozilla/5.0'}
centers = {}


def fetch_cached(adcode):
    fn = f'{OUT}/{adcode}.json'
    if os.path.exists(fn) and os.path.getsize(fn) > 100:
        try:
            return json.load(open(fn))
        except Exception:
            pass
    for i in range(4):
        try:
            req = urllib.request.Request(f'https://geo.datav.aliyun.com/areas_v3/bound/{adcode}_full.json', headers=HDR)
            with urllib.request.urlopen(req, timeout=40) as r:
                data = json.loads(r.read().decode('utf-8'))
            json.dump(data, open(fn, 'w'))
            return data
        except Exception:
            time.sleep(1.5 + i * 2 + random.random())
    return None


def fetch_one(adcode):
    fn = f'{OUT}/{adcode}.json'
    if os.path.exists(fn) and os.path.getsize(fn) > 100:
        try:
            return json.load(open(fn))
        except Exception:
            pass
    for i in range(4):
        try:
            req = urllib.request.Request(f'https://geo.datav.aliyun.com/areas_v3/bound/{adcode}.json', headers=HDR)
            with urllib.request.urlopen(req, timeout=40) as r:
                data = json.loads(r.read().decode('utf-8'))
            json.dump(data, open(fn, 'w'))
            return data
        except Exception:
            time.sleep(1.5 + i * 2 + random.random())
    return None


jobs = []
for p in pca:
    pcode = p['code'][:2] + '0000'
    d = fetch_cached(pcode)
    if not d:
        print('prov fail', p['name']); continue
    for f in d.get('features', []):
        pr = f['properties']
        lvl = pr.get('level')
        if lvl == 'district':
            c = pr.get('center') or pr.get('centroid')
            if c: centers[pr['name']] = c
        else:
            jobs.append(pr.get('adcode'))

print('city jobs', len(jobs))
missing = []
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
    results = list(ex.map(lambda a: (a, fetch_cached(a)), jobs))

for adcode, d in results:
    if not d:
        missing.append(adcode); continue
    feats = d.get('features', [])
    if not feats:
        d2 = fetch_one(adcode)
        if d2:
            feats = d2.get('features', [])
    for f in feats:
        pr = f['properties']
        c = pr.get('center') or pr.get('centroid')
        if c: centers[pr['name']] = c
    if not feats:
        missing.append(adcode)

print('centers', len(centers), 'missing', len(missing), missing[:10])
json.dump(centers, open(f'{BASE}/county_centers.json', 'w'), ensure_ascii=False)
