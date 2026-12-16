# -*- coding: utf-8 -*-
"""v2 用の素材抽出（KANJIDIC2 / KanjiVG / JmdictFurigana）→ data/onkei2_src.json"""
import gzip, re, json, os, sys, collections, xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "..", "data")

def kata2hira(s): return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)
UNVOICE = dict(zip("がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ", "かきくけこさしすせそたちつてとはひふへほはひふへほ"))

def load():
    kd = {}
    for c in ET.parse(gzip.open(os.path.join(DATA, "kanjidic2.xml.gz"))).getroot().iter("character"):
        lit = c.findtext("literal")
        q = [x.text for x in c.findall("query_code/q_code[@qc_type='skip']") if not x.get("skip_misclass")]
        g = c.findtext("misc/grade"); f = c.findtext("misc/freq")
        kd[lit] = dict(rad=int(c.find("radical/rad_value[@rad_type='classical']").text), sc=int(c.findtext("misc/stroke_count")),
                       skip=q[0] if q else "4-1-1",
                       on=[kata2hira(r.text) for r in c.iter("reading") if r.get("r_type") == "ja_on"],
                       kun=[r.text for r in c.iter("reading") if r.get("r_type") == "ja_kun"],
                       grade=int(g) if g else 99, freq=int(f) if f else 99999)
    # KanjiVG: 上位構成要素・位置・音符
    txt = gzip.open(os.path.join(DATA, "kanjivg.xml.gz")).read().decode()
    kv = {}
    for m in re.finditer(r'<kanji id="kvg:kanji_([0-9a-f]+)">(.*?)</kanji>', txt, re.S):
        ch = chr(int(m.group(1), 16)); depth = 0; tops = []; phon = None
        for t in re.finditer(r'<(/?)g\b([^>]*?)(/?)>', m.group(2)):
            if t.group(1): depth -= 1; continue
            a = dict(re.findall(r'kvg:(\w+)="([^"]*)"', t.group(2))); depth += 1
            if "phon" in a and phon is None: phon = a["phon"]
            if depth == 2: tops.append({k: a.get(k) for k in ("element", "original", "position", "radical", "part")})
            if t.group(3): depth -= 1
        kv[ch] = dict(tops=tops, phon=phon)
    # JmdictFurigana: 漢字1字に対応する読みの出現語数
    cnt = collections.defaultdict(collections.Counter)
    for line in open(os.path.join(DATA, "JmdictFurigana.txt"), encoding="utf-8"):
        p = line.rstrip("\n").split("|")
        if len(p) < 3: continue
        for span in p[2].split(";"):
            if ":" not in span: continue
            idx, rd = span.split(":", 1)
            if "-" in idx: continue
            i = int(idx)
            if i < len(p[0]): cnt[p[0][i]][rd] += 1
    return kd, kv, cnt

def canon_readings(v):
    """KANJIDIC2 の読み → [(かな, 'on'|'kun')]（送り仮名・接辞記号を除去）"""
    out = [(r, "on") for r in v["on"]]
    for r in v["kun"]:
        b = r.replace("-", "").split(".")[0]
        if b and (b, "kun") not in out: out.append((b, "kun"))
    return out

def score_readings(ch, v, cnt):
    """各読みが辞書の語でいくつ使われているか（連濁・促音化も元の読みに寄せて数える）"""
    cands = canon_readings(v); sc = collections.Counter()
    for rd, n in cnt.get(ch, {}).items():
        forms = {rd, UNVOICE.get(rd[0], rd[0]) + rd[1:]}
        if rd.endswith("っ"): forms |= {rd[:-1] + x for x in "つくちきう"}
        for r, kind in cands:
            if r in forms: sc[(r, kind)] += n; break
    return cands, sc

def pick_reading(ch, v, cnt, on_bonus=1.2):
    cands, sc = score_readings(ch, v, cnt)
    if not cands: return "", "none", 0
    best = max(cands, key=lambda rk: (sc[rk] * (on_bonus if rk[1] == "on" else 1.0), -cands.index(rk)))
    return best[0], best[1], sc[best]

if __name__ == "__main__":
    kd, kv, cnt = load()
    src = {}
    for ch, v in kd.items():
        rd, kind, n = pick_reading(ch, v, cnt)
        src[ch] = dict(v, reading=rd, rkind=kind, rcount=n, kvg=kv.get(ch))
    json.dump(src, open(os.path.join(DATA, "onkei2_src.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for ch in "木森林持待特時海河語誤日月水生行":
        s = src[ch]; print(ch, s["reading"], s["rkind"], s["rcount"], "| v1:", (s["on"] or [""])[0], "| phon:", (s["kvg"] or {}).get("phon"), [t["element"] for t in (s["kvg"] or {"tops": []})["tops"]])
