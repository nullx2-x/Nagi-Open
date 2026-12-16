# -*- coding: utf-8 -*-
"""ONKEI v2 表ジェネレータ。入力: data/onkei2_src.json（onkei2_prep.py が作る）。出力: data/onkei2_kanji.json, onkei2_tables.h"""
import json, os, sys, zlib, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import onkei as v1, onkei2
DATA = os.path.join(HERE, "..", "data")
ENCLOSE = {"tare", "nyo", "kamae", "kamaec", "tarec", "nyoc"}

def jis_sets():
    L1, L2 = [], []
    for row in range(16, 85):
        for cell in range(1, 95):
            try: ch = bytes([0xA0 + row, 0xA0 + cell]).decode("euc_jp")
            except UnicodeDecodeError: continue
            (L1 if row < 48 else L2).append(ch)
    return L1, L2

def component(s):
    """音符(kvg:phon) → 部首以外の上位部品 → (KanjiVG外) SKIP形状 の順で部品名を決める"""
    k = s["kvg"]
    if k:
        if k["phon"]: return k["phon"]
        tops = [t for t in k["tops"] if t["element"]]
        if len(tops) >= 2:
            nr = [t for t in tops if not t["radical"]] or tops[1:]
            return nr[-1]["element"]
        return ""
    return "SKIP" + s["skip"]

def layout(s):
    k = s["kvg"]
    if k and k["tops"]:
        ps = {t["position"] for t in k["tops"]}
        if ps & {"left", "right"}: return 0
        if ps & {"top", "bottom"}: return 1
        if ps & ENCLOSE: return 2
    return int(s["skip"][0]) - 1 if s["skip"][0] in "123" else 3

def kata(s): return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)
def m2(rd):
    k = kata(rd); n = 2 if len(k) > 1 and k[1] in "ャュョ" else 1
    r = k[n:n + 1]
    return 0 if not r else 1 if r == "ン" else 2 if r in "ウイ" else 3

N_RANKED = 200   # 使用頻度上位200部品は固有ID(1..200)、残りはハッシュで 201..255 に畳む
RANK = {}
def comp_id(name, salt=0):
    if not name: return 0
    if name in RANK and not salt: return RANK[name]
    return N_RANKED + 1 + zlib.crc32(("%s#%d" % (name, salt) if salt else name).encode()) % (255 - N_RANKED)

def build(jis_only=False):
    src = json.load(open(os.path.join(DATA, "onkei2_src.json"), encoding="utf-8"))
    L1, L2 = jis_sets()
    chars = (L1 + L2) if jis_only else list(src)
    jis = set(L1 + L2)
    cnt = collections.Counter(component(src[c]) for c in chars if component(src[c]) and not component(src[c]).startswith("SKIP"))
    RANK.clear(); RANK.update({n: i + 1 for i, (n, _) in enumerate(cnt.most_common(N_RANKED))})
    # 頻度順（JIS・頻度・コードポイント）で割り当て、DIS(3bit=8)が溢れたら部品ハッシュに塩を足して再配置
    order = sorted(chars, key=lambda c: (c not in jis, src[c]["freq"], ord(c)))
    groups = collections.defaultdict(list); table = {}; salted = []
    for ch in order:
        s = src[ch]; name = component(s); salt = 0
        while True:
            key = (s["rad"], comp_id(name, salt), layout(s), m2(s["reading"]), v1.reading_P(kata(s["reading"])))
            if len(groups[key]) < 8: break
            salt += 1
        if salt: salted.append(ch)
        dis = len(groups[key]); groups[key].append(ch)
        rad, cid, lay, mm, p = key
        table[ch] = (rad << 24) | (cid << 16) | (lay << 14) | (mm << 12) | (dis << 9) | p
    return table, src, salted

def write_c(table, path):
    onkei2._KANJI = table; onkei2._DEC = None
    small = {}
    for c in list(range(0x00, 0x80)) + list(range(0x3000, 0x3100)) + list(range(0xFF01, 0xFFA0)) + [0x2026, 0x2025]:
        code = onkei2.encode(chr(c))
        if not (code >> 24 == 0 and (code >> 22) & 3 == 2): small[c] = code
    ent = sorted([(ord(ch), code) for ch, code in table.items()] + list(small.items()))
    by_code = sorted(range(len(ent)), key=lambda i: ent[i][1])
    with open(path, "w", encoding="utf-8") as f:
        f.write("/* 自動生成: gen_tables2.py。ONKEI-32 v2。データ: KANJIDIC2 (C) EDRDG CC BY-SA 4.0 / SKIP (C) Jack Halpern CC BY-SA 4.0 /\n"
                " * KanjiVG (C) Ulrich Apel CC BY-SA 3.0 / JmdictFurigana (Doublevil, JMdict由来) CC BY-SA */\n")
        f.write("#pragma once\n#include <stdint.h>\n#define ONKEI2_N %d\n" % len(ent))
        f.write("static const uint32_t onkei2_cp[ONKEI2_N] = {%s};\n" % ",".join(str(c) for c, _ in ent))
        f.write("static const uint32_t onkei2_code[ONKEI2_N] = {%s};\n" % ",".join(str(k) for _, k in ent))
        f.write("static const uint16_t onkei2_by_code[ONKEI2_N] = {%s};\n" % ",".join(str(i) for i in by_code))
    return len(ent), len(ent) * 10

if __name__ == "__main__":
    jis_only = "--jis-only" in sys.argv
    table, src, salted = build(jis_only)
    sfx = "_jis" if jis_only else ""
    json.dump(table, open(os.path.join(DATA, "onkei2_kanji%s.json" % sfx), "w", encoding="utf-8"), ensure_ascii=False)
    n, b = write_c(table, os.path.join(HERE, "onkei2_tables%s.h" % sfx))
    print("v2 kanji=%d  再ハッシュ=%d字 %s  C表 entries=%d bytes=%d" % (len(table), len(salted), "".join(salted[:20]), n, b))
