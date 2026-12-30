#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《中国民间故事集成》出处地名抽取（jindai / postgres 直连）

数据源：jindai 库 file_metadata.path LIKE 'Series/中国民间故事集成/%' 的 31 卷，
        用 paragraph 表（排除 pagenum LIKE 'A%' 的旧 OCR 旁路副本），
        以 ctid 还原卷内段落顺序（同 source_id 在同一 hash 分区，ctid 即插入顺序）。

流程：
  1) story_units():  按文末「讲述者/采录者/流传地区/采录于」尾块切分故事单元；
  2) extract():      在单元文本里找四类出处证据 —— 标题括号（流传地区）、
                     「采录于X」「流传地区：X」、讲述者住址、篇首地名；
  3) pick():         按优先级（标题括号 > 采录地点 > 流传地区 > 篇首 > 讲述者住址）
                     取一个地名作为「出处地名」，并记录依据类型。

用法：
  python3 extract_places.py --outdir . --sample 200 --seed 20261230

输出：stories_places.json（全量）、sample_200.csv / sample_200.json（抽样）、stats.json
"""
import argparse
import collections
import difflib
import csv
import json
import os
import random
import re
import unicodedata

import psycopg2

CONN = dict(host="172.24.1.230", port=5432, user="myuser", password="mypassword", dbname="jindai")

T2S = str.maketrans({
    '黃': '黄', '滿': '满', '満': '满', '縣': '县', '區': '区', '巿': '市',
    '臺': '台', '龍': '龙', '興': '兴', '門': '门', '國': '国',
    '陽': '阳', '陰': '阴', '華': '华', '東': '东', '嶺': '岭', '寧': '宁', '寶': '宝', '橋': '桥',
    '鎮': '镇', '莊': '庄', '溝': '沟', '營': '营', '關': '关', '遼': '辽', '齊': '齐', '濱': '滨',
    '輝': '辉', '幫': '帮', '濟': '济', '煙': '烟', '盧': '卢', '麗': '丽', '潯': '浔', '贛': '赣',
    '閩': '闽', '陝': '陕', '肅': '肃', '樂': '乐', '廣': '广', '澤': '泽', '鄉': '乡',
})
SUFFIX = r'(?:自治县|自治州|各族自治县|县|市|区|旗|地区)'
PLACE_FULL = re.compile(r'^[\u4e00-\u9fa5]{1,8}' + SUFFIX + r'$')
JUNK = {'地区', '县', '市', '区', '旗', '市区', '郊区', '城区', '各县', '全县', '该县', '本县', '本地区',
        '各民族', '部分地区', '有些地区', '一些地区', '少数民族地区', '民族地区', '革命根据地', '根据地',
        '解放区', '边区', '游击区', '自治区', '山区', '牧区', '农区', '林区', '矿区', '灾区',
        '自治县', '自治州', '各县市', '县市'}
ETH_RE = re.compile(r'^(?:[^（）()]{0,10}?(?:族|人|八旗))\s*[-‐‑–—*＊•·、,，]?\s*')

TITLE_RE = re.compile(r'(?<![\d])(\d{1,4})\s*[.．、,，*＊&＆]?\s*'
                      r'([^\s\d，。！？；、“”"（）()]{2,24}?)\s*[（(]\s*([^（）()\n]{1,16}?)\s*[)）]')
HEAD_RE = re.compile(r'^[（(【\[]?\s*(?:[\u4e00-\u9fa5]{0,8}(?:族|人)\s*[-‐‑–—*＊•·、]?\s*)?'
                     r'([\u4e00-\u9fa5]{2,8}' + SUFFIX + r')\s*[）)】\]]?')
CROP_RE = re.compile(r'(?:采录于|采录地点[:：]?\s*|采录地点为|采录地点是)\s*([\u4e00-\u9fa5]{1,8}' + SUFFIX + r')')
LIU_RE = re.compile(r'流传地区[:：]?\s*([\u4e00-\u9fa5]{1,10}(?:' + SUFFIX + r'|[、/][\u4e00-\u9fa5]{1,8}' + SUFFIX + r')?)')
ANY_PLACE_RE = re.compile(r'([\u4e00-\u9fa5]{2,8}' + SUFFIX + r')')
TAIL_MARK = re.compile(r'讲述者|采录者|记录者|流传地区|采录于')
PRIORITY = ['标题括号', '采录地点', '流传地区', '篇首地名', '讲述者地址']


def _valid_place(s):
    """地名形态校验：长度、尾缀、虚词/粘连噪声检查。"""
    if not re.match(r'^[\u4e00-\u9fa5]{1,12}' + SUFFIX + r'$', s) or s in JUNK or len(s) < 2:
        return False
    if re.search(r'(县|市|区|旗|州|盟|地区).', s[:-2]):        # 中间再出现县级后缀 = 粘连
        return False
    if re.search(r'[录采纳讲求述者岁男女年月日的地得了与及等这那是为把被让着过来去在于故]', s[1:]):
        return False
    return True


def norm_place(raw):
    """地名归一化：全角→半角、繁→简（字表）、去「今/现/原」等前缀、去民族前缀、校验形态。
    含「自治」的整串先按地名直接认（酉阳土家族苗族自治县），不含自治才剥民族前缀（土族互助县→互助县）。"""
    s = re.sub(r'\s+', '', unicodedata.normalize('NFKC', raw or '')).translate(T2S)
    s = re.sub(r'^[（(【\[]+|[）)】\]]+$', '', s)
    for _ in range(3):                       # 反复剥「岁/年/月/日/数字」「今/现/于/在」等前缀
        s = re.sub(r'^[岁年月日\d]+', '', s)
        s = re.sub(r'^(今|现|原|属|在|于|由|从|到|位于|过去|现在|如|据)', '', s)
    s = re.sub(r'[（(）)]', '', s)
    if '自治' in s:
        return s if _valid_place(s) else None
    m = ETH_RE.match(s)
    if m and len(s) > m.end():
        s2 = s[m.end():]
        if _valid_place(s2):
            return s2
    return s if _valid_place(s) else None


def load(conn):
    cur = conn.cursor()
    cur.execute("""SELECT f.title, f.id FROM file_metadata f
                   WHERE f.path LIKE 'Series/中国民间故事集成/%%' ORDER BY f.title""")
    vols = [(r[0], str(r[1])) for r in cur.fetchall()]
    data = {}
    for name, fid in vols:
        cur.execute("""SELECT ctid::text, source_page, coalesce(pagenum,''), content
                       FROM paragraph WHERE source_id=%s
                         AND coalesce(pagenum,'') NOT LIKE 'A%%'
                         AND content IS NOT NULL AND length(content) >= 6
                       ORDER BY ctid""", (fid,))
        data[name] = cur.fetchall()
    return data


def story_units(rows):
    """按文末 讲述者/采录者/流传地区 尾块切分故事单元。"""
    units, buf = [], []
    start_page, start_pnum = None, None
    for ctid, page, pnum, content in rows:
        if start_page is None:
            start_page, start_pnum = page, pnum
        if TAIL_MARK.search(content):
            cuts = [m.end() for m in re.finditer(
                r'采录于[\u4e00-\u9fa5]{0,12}(?:' + SUFFIX + r')?[\u4e00-\u9fa5]{0,10}', content)]
            cuts += [m.end() for m in ANY_PLACE_RE.finditer(content)]
            end = max(cuts) if cuts else len(content)
            tm = TITLE_RE.search(content)
            if tm:                       # 尾块后若接了下一条标题，切在标题前
                end = min(end, tm.start())
            buf.append(content[:end])
            text = '\n'.join(buf).strip()
            if len(text) >= 3:
                units.append({'text': text, 'source_page': start_page, 'pagenum': start_pnum})
            rest = content[end:].strip()
            buf = [rest] if rest else []
            start_page, start_pnum = page, pnum
        else:
            buf.append(content)
    if buf:
        text = '\n'.join(buf).strip()
        if len(text) >= 3:
            units.append({'text': text, 'source_page': start_page, 'pagenum': start_pnum})
    return units


def extract(u):
    """返回 (篇名, 标题括号地名, 证据列表[(类型, 地名, 证据原文)])"""
    t = u['text']
    ev = []
    cands = [m for m in TITLE_RE.finditer(t[:400])
             if not re.search(r'[采讲年月日岁页]', m.group(2))]
    tm = cands[-1] if cands else None      # 标题紧挨括号，取最靠后一个合法标题
    title, title_place = None, None
    if tm:
        title = tm.group(2).strip()
        p = norm_place(tm.group(3))
        if p:
            title_place = p
            ev.append(('标题括号', p, tm.group(0)))
    for m in CROP_RE.finditer(t):
        p = norm_place(m.group(1))
        if p:
            ev.append(('采录地点', p, m.group(0)))
    for m in LIU_RE.finditer(t):
        p = norm_place(m.group(1))
        if p:
            ev.append(('流传地区', p, m.group(0)))
    for m in re.finditer(r'讲述者[^\n]{0,90}', t):
        for mm in ANY_PLACE_RE.finditer(m.group(0)):
            p = norm_place(mm.group(1))
            if p:
                ev.append(('讲述者地址', p, m.group(0)[:90]))
    for line in t.split('\n')[:4]:          # 篇首地名：允许出现在单元前几行的行首
        hm = HEAD_RE.match(line.lstrip())
        if hm:
            p = norm_place(hm.group(1))
            if p:
                ev.append(('篇首地名', p, line[:30]))
                break
    return title, title_place, ev


def pick(ev):
    for k in PRIORITY:
        hits = [p for t, p, _ in ev if t == k]
        if hits:
            return collections.Counter(hits).most_common(1)[0][0], k
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', default='.')
    ap.add_argument('--sample', type=int, default=200)
    ap.add_argument('--seed', type=int, default=20261230)
    ap.add_argument('--min-len', type=int, default=60, help='抽样框架：单元文本最短字符数')
    args = ap.parse_args()

    conn = psycopg2.connect(**CONN)
    data = load(conn)
    allrec, stats = [], []
    for name, rows in data.items():
        units = story_units(rows)
        recs = []
        for i, u in enumerate(units):
            title, tplace, ev = extract(u)
            place, how = pick(ev)
            recs.append({
                'uid': f"{name}-{i}", 'vol': name, 'title': title,
                'place': place, 'how': how, 'title_place': tplace,
                'pagenum': u['pagenum'], 'source_page': u['source_page'],
                'evidence': [{'type': t, 'place': p, 'ctx': c} for t, p, c in ev],
                'text': u['text'][:4000], 'text_len': len(u['text']),
            })
        allrec += recs
        stats.append({'vol': name, 'paras': len(rows), 'stories': len(units),
                      'with_place': sum(1 for r in recs if r['place'])})

    # ---- 置信度 + OCR 校正候选 ----
    pfreq = collections.Counter(r['place'] for r in allrec if r['place'])
    by_vol = collections.defaultdict(list)
    for r in allrec:
        if r['place'] and pfreq[r['place']] >= 5:      # 卷内高频地名做校正词表
            by_vol[r['vol']].append(r['place'])
    for r in allrec:
        p0 = r['place']
        r['place_freq'] = pfreq.get(p0, 0) if p0 else 0
        r['place_conf'] = ('高' if r['place_freq'] >= 5 else ('中' if r['place_freq'] >= 2 else '低')) if p0 else '无'
        r['place_suggest'] = None
        if p0 and r['place_conf'] == '低':
            vs = list(set(by_vol.get(r['vol'], [])))     # 优先同卷同名库
            cand = difflib.get_close_matches(p0, vs, n=1, cutoff=0.6)
            if not cand:
                cand = difflib.get_close_matches(p0, [x for x, c in pfreq.most_common(1500) if c >= 5], n=1, cutoff=0.6)
            if cand and cand[0] != p0:
                r['place_suggest'] = cand[0]

    os.makedirs(args.outdir, exist_ok=True)
    # 全量落盘只留精简字段（不含长正文，控制体量）；抽样文件另存全文
    slim = [{k: v for k, v in r.items() if k != 'text'} for r in allrec]
    for r in slim:
        r['text_head'] = None
    for r, full in zip(slim, allrec):
        r['text_head'] = full['text'][:80]
    json.dump(slim, open(os.path.join(args.outdir, 'stories_places.json'), 'w'), ensure_ascii=False)

    total = len(allrec)
    got = sum(1 for r in allrec if r['place'])
    howc = collections.Counter(r['how'] for r in allrec if r['place'])
    places = collections.Counter(r['place'] for r in allrec if r['place'])
    print(f"卷数={len(stats)}  段落={sum(s['paras'] for s in stats)}  故事单元={total}  有出处地名={got} ({got/total*100:.1f}%)")
    print('依据分布:', dict(howc))
    print('地名去重数:', len(places), ' top10:', places.most_common(10))
    for s in stats:
        print(f"  {s['vol']:5s} 故事={s['stories']:5d} 有地名={s['with_place']:5d} {s['with_place']/max(s['stories'],1)*100:5.1f}%")

    frame = [r for r in allrec if r['text_len'] >= args.min_len]
    random.seed(args.seed)
    sample = random.sample(frame, min(args.sample, len(frame)))
    sm_got = sum(1 for r in sample if r['place'])
    print(f"抽样 n={len(sample)}  有出处地名={sm_got} ({sm_got/len(sample)*100:.1f}%)")
    print('抽样置信度:', dict(collections.Counter(r['place_conf'] for r in sample)))
    json.dump(sample, open(os.path.join(args.outdir, f'sample_{len(sample)}.json'), 'w'), ensure_ascii=False)
    with open(os.path.join(args.outdir, f'sample_{len(sample)}.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['编号', '卷', '篇名', '印刷页', '出处地名', '依据字段', '置信度', 'OCR校正候选',
                    '证据原文', '文本起首(60字)'])
        for r in sample:
            ctx = r['evidence'][0]['ctx'] if r['evidence'] else ''
            w.writerow([r['uid'], r['vol'], r['title'] or '', r['pagenum'] or '', r['place'] or '',
                        r['how'] or '', r['place_conf'], r['place_suggest'] or '',
                        ctx[:120], r['text'][:60].replace('\n', ' ')])
    json.dump({'stats': stats, 'how': dict(howc), 'total': total, 'with_place': got,
               'sample_n': len(sample), 'sample_with_place': sm_got},
              open(os.path.join(args.outdir, 'stats.json'), 'w'), ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
