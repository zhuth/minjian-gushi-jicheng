"""历史地名版：仅修 OCR 误字，不做撤县设区/更名/合并归并 —— 生成数据集供地图使用。"""
import json, collections, math

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'
D = f'{BASE}/data'

rows = json.load(open(f'{D}/correction_table.json'))
scoped = json.load(open(f'{D}/all_centers_prov.json'))
stories = json.load(open(f'{D}/stories_liu.json'))

# 人工校订里「OCR 改回来的是历史名（不是今名）」的对照：orig -> 历史名（今名看 canon）
HIST_FIX = {
    '南市区': '南市区', '闸北区': '闸北区', '西郊区': '西郊区', '南郊区': '南郊区',
    '北郊区': '北郊区', '东郊区': '东郊区', '新会县': '新会县', '宣式区': '宣武区',
    '江北县': '江北县', '式清县': '武清县', '宝城县': '宝坻县', '宝圾县': '宝坻县',
    '宝址县': '宝坻县', '宝土氐县': '宝坻县', '柱平县': '茌平县', '咼陵县': '高陵县',
    '安寒县': '安塞县', '那县': '郧县', '却县': '酃县', '部县': '酃县', '郸县': '郫县',
    '郵县': '鄞县', '燥县': '嵊县', '噪县': '嵊县', '监安县': '临安县', '平县': '原平县',
    '化县': '化县', '枝城市': '枝城市', '楚庆县': '延庆县', '逋县': '通县',
    '储县': '儋县', '丹彳走县': '丹徒县', '丹伏县': '丹徒县', '丹茯县': '丹徒县',
    '丹扶县': '丹徒县', '丹後县': '丹徒县', '幵江县': '邗江县', '干卩江县': '邗江县',
    '喀左县': '喀喇沁左翼蒙古族自治县',
}


def hist_name(r):
    """返回 (历史名, 今属说明)"""
    m, o, c = r['method'], r['orig'], r['canon']
    if r.get('hist'):
        return r['hist'], c
    if m in ('现行县级', '现行地级市', '同名择一(按卷省)', '简称补全(自治县全称)',
             'OCR模糊校正', 'OCR校正(县市混写)'):
        return o, c
    if m.startswith('区划沿革'):
        return o, c            # 原记载本身就是历史名：保留
    if m == '人工校订':
        if o in HIST_FIX:
            return HIST_FIX[o], c
        return c, c
    return o, c                # 待核


agg = collections.defaultdict(lambda: {'n': 0, 'succ': set()})
for r in rows:
    h, succ = hist_name(r)
    key = (r['prov'], h)
    agg[key]['n'] += r['n']
    agg[key]['succ'].add(succ)

# 每县示例篇名（按历史名归）
ex = collections.defaultdict(list)
for s in stories:
    pass

# 中心点：历史名自己有 → 用自己；否则用今属单位的中心点 + 抖动（同一今属下的多个历史名散开）
used = collections.defaultdict(int)
counties = []
for (prov, h), v in sorted(agg.items(), key=lambda x: -x[1]['n']):
    succ = sorted(v['succ'])[0]
    pt = scoped.get(f'{prov}||{h}')
    note = ''
    j = 0
    if not pt:
        base = scoped.get(f'{prov}||{succ}')
        if not base:
            continue
        k = used[(prov, succ)]
        used[(prov, succ)] += 1
        pt = base
        j = k + 1
        note = f'今属{succ}'
    counties.append({'n': h, 'p': prov, 'c': note or succ, 'v': v['n'],
                     'x': round(pt[0], 6), 'y': round(pt[1], 6), 'j': j, 'e': []})

st = json.load(open(f'{D}/stats_liu.json'))
data = {
    'total': st['total'], 'vols': 31,
    'provinces': [{'name': p['name'], 'v': p['n']} for p in st['by_prov']],
    'counties': counties,
    'stats': {'counties': len(counties), 'cities': st['stats']['cities'] if 'stats' in st else len(st['by_city'])},
}
json.dump(data, open(f'{D}/stats_hist.json', 'w'), ensure_ascii=False)
print('hist counties', len(counties), 'sum', sum(c['v'] for c in counties))
print('top15:', [(c['n'], c['p'], c['v'], c['c']) for c in counties[:15]])
print('jittered', sum(1 for c in counties if c['c'].startswith('今属')))
