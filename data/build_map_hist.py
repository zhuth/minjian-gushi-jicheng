import json, os

BASE = '/mnt/repo/workspace/Drafts/民间故事集成_出处地名'
D = f'{BASE}/data'

# 1) 清理历史名：若原记载只是「民族前缀+今名」，用今名
rows = json.load(open(f'{D}/correction_table.json'))
for r in rows:
    c = r.get('canon') or ''
    o = r['orig']
    if c and (o.endswith(c) or c.endswith(o)) and o != c:
        r['hist'] = c if len(c) < len(o) else o
json.dump(rows, open(f'{D}/correction_table.json', 'w'), ensure_ascii=False, indent=1)

# 重新生成历史地名数据集
os.system(f'cd {D} && /usr/bin/python3 build_hist_dataset.py > /dev/null')

geo = json.load(open(f'{D}/100000_full.json'))
GEO_RAW = json.loads(json.dumps(geo))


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
geo['features'] = [f for f in geo['features'] if f['properties'].get('name') != '南海诸岛']


def _in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def in_province(x, y, provname):
    for f in GEO_RAW['features']:
        if f['properties'].get('name') == provname:
            g = f['geometry']
            polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
            for poly in polys:
                if _in_ring(x, y, poly[0]):
                    return True
            return False
    return True


import math
data = json.load(open(f'{D}/stats_hist.json'))
kept, dropped = [], []
for c in data['counties']:
    j = c.get('j', 0)
    if j:
        bx, by = c['x'], c['y']
        placed = False
        for rad in (0.055, 0.04, 0.028, 0.016):
            ang = j * 2.399963
            r = rad * math.sqrt(j + 1)
            x, y = bx + r * math.cos(ang), by + r * math.sin(ang)
            if in_province(x, y, c['p']):
                c['x'], c['y'] = round(x, 6), round(y, 6)
                placed = True
                break
        if not placed:
            c['x'], c['y'] = bx, by
        c.pop('j', None)
    if in_province(c['x'], c['y'], c['p']):
        kept.append(c)
    else:
        dropped.append((c['p'], c['n'], c['x'], c['y']))
data['counties'] = kept
data['stats']['counties'] = len(kept)
print('kept', len(kept), 'dropped(outside)', len(dropped), dropped[:5])
print('sum', sum(c['v'] for c in kept), 'of', data['total'])
print('top15', [(c['n'], c['v']) for c in kept[:15]])

tmpl = open(f'{D}/map_template.html', encoding='utf-8').read()
tmpl = tmpl.replace('<title>中国民间故事集成 · 流传地区分布</title>',
                    '<title>中国民间故事集成 · 流传地区分布（历史地名版）</title>')
tmpl = tmpl.replace('<h1>《中国民间故事集成》流传地区分布</h1>',
                    '<h1>《中国民间故事集成》流传地区分布（历史地名版）</h1>')
tmpl = tmpl.replace('<p>31 卷 · 按篇名括号所记「流传地区」口径 · 已做 OCR 误字与撤县设区/更名校正</p>',
                    '<p>31 卷 · 按篇名括号所记「流传地区」口径 · <b>只修正 OCR 误字，保留成卷年代的历史地名</b>（不做撤县设区/更名/合并归并）</p>')
old_note = "document.getElementById('note').innerHTML =\n  '口径：取每篇标题括号内的「流传地区」（凡例规定），如「552.天鲤鱼（萧县）」。云南两卷标题只标族属（如「（彝族）」），故不在本图统计内。' +\n  '地名已校正 OCR 误字（如 薪春县→蕲春县）与区划变更（如 上海县→闵行区、延庆县→延庆区），原记载与更正记载见《地名修正表.csv》。';"
new_note = ("document.getElementById('note').innerHTML =\n"
            "  '历史地名版：只修 OCR 错字（如 薪春县→蕲春县、虫工口区→虹口区），保留卷内写的历史地名（上海县、南市区、卢湾区、川沙县、塘沽区、崇文区…），不并入今天的区。' +\n"
            "  '这类已撤销的县级单位没有现成中心点，用其「今属」单位的中心点按黄金角散开摆放（提示框注明「今属X」），不代表精确位置。' +\n"
            "  '如上海市黄浦区在此版为 92 篇（原黄浦区），南市区 39、卢湾区 24 各自单列，不再合成 155 篇。';")
assert old_note in tmpl
tmpl = tmpl.replace(old_note, new_note)

echarts_js = open(f'{D}/echarts.min.js', encoding='utf-8').read()
LINK = '<p style="margin:8px 0 0;font-size:13px"><a href="地图_流传地区分布.html" style="color:#2b6cb0">← 今地名版（已并入今天的区，黄浦区合计 155）</a></p>\n  <div class="kpis" id="kpis"></div>'
html = tmpl.replace('<div class="kpis" id="kpis"></div>', LINK)
html = html.replace('__ECHARTS__', echarts_js)
html = html.replace('__GEO__', json.dumps(geo, ensure_ascii=False, separators=(',', ':')))
html = html.replace('__DATA__', json.dumps(data, ensure_ascii=False, separators=(',', ':')))
import csv
with open(f'{BASE}/统计_按县级_历史地名.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f); w.writerow(['省', '历史地名（原记载，仅修OCR）', '今属', '篇数'])
    for c in kept:
        w.writerow([c['p'], c['n'], c['c'], c['v']])
out = f'{BASE}/地图_流传地区分布_历史地名版.html'
open(out, 'w', encoding='utf-8').write(html)
print('wrote', out, os.path.getsize(out) // 1024, 'KB')
