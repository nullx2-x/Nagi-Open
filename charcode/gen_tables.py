# -*- coding: utf-8 -*-
"""
ONKEI-32 表ジェネレータ。KANJIDIC2(CC BY-SA 4.0, EDRDG) から漢字コード表を作り、
Python用JSONと C ヘッダ（ESP32/507SH 共通）を出力する。標準ライブラリのみ。
使い方: python3 gen_tables.py [--jis-only]
"""
import gzip, json, os, sys, collections, xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import onkei
DATA = os.path.join(HERE, "..", "data")

def jis_sets():
    L1, L2 = [], []
    for row in range(16, 85):
        for cell in range(1, 95):
            try: ch = bytes([0xA0 + row, 0xA0 + cell]).decode("euc_jp")
            except UnicodeDecodeError: continue
            (L1 if row < 48 else L2).append(ch)
    return L1, L2

def hira2kata(s): return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)

def load_kanjidic():
    out = {}
    root = ET.parse(gzip.open(os.path.join(DATA, "kanjidic2.xml.gz"))).getroot()
    for c in root.iter("character"):
        lit = c.findtext("literal")
        q = [x for x in c.findall("query_code/q_code[@qc_type='skip']") if not x.get("skip_misclass")]
        on = [r.text for r in c.iter("reading") if r.get("r_type") == "ja_on"]
        kun = [r.text for r in c.iter("reading") if r.get("r_type") == "ja_kun"]
        freq = c.findtext("misc/freq")
        out[lit] = dict(rad=int(c.find("radical/rad_value[@rad_type='classical']").text),
                        skip=q[0].text if q else "4-1-1", on=on, kun=kun,
                        freq=int(freq) if freq else 99999)
    return out

def feature_key(v):
    lay, pa, pb = [int(x) for x in v["skip"].split("-")]
    rd = v["on"][0] if v["on"] else (v["kun"][0].lstrip("-").split(".")[0] if v["kun"] else "")
    return (v["rad"], lay - 1, min(pa, 15), min(pb, 15), onkei.reading_P(hira2kata(rd)))

def build(jis_only=False):
    kd = load_kanjidic()
    L1, L2 = jis_sets()
    chars = (L1 + L2) if jis_only else list(kd)
    groups = collections.defaultdict(list)
    for ch in chars: groups[feature_key(kd[ch])].append(ch)
    table = {}
    for k, chs in groups.items():
        chs.sort(key=lambda c: (kd[c]["freq"], ord(c)))   # よく使う字ほど DIS=0
        assert len(chs) <= 16, (k, chs)
        rad, lay, pa, pb, p = k
        for dis, ch in enumerate(chs):
            table[ch] = (1 << 31) | (rad << 23) | (lay << 21) | (pa << 17) | (pb << 13) | (dis << 9) | p
    return table, kd, L1, L2

def write_c(table, path):
    onkei._KANJI = table; onkei._DEC = None
    # かな・記号は規則から作った小さな表を同梱（C側は表引きのみ）
    small = {}
    for c in list(range(0x00, 0x80)) + list(range(0x3000, 0x3100)) + list(range(0xFF01, 0xFFA0)) + [0x2026, 0x2025]:
        ch = chr(c); code = onkei.encode(ch)
        if code >> 29 != 2: small[c] = code
    ent = sorted([(ord(ch), code) for ch, code in table.items()] + list(small.items()))
    by_code = sorted(range(len(ent)), key=lambda i: ent[i][1])
    with open(path, "w", encoding="utf-8") as f:
        f.write("/* 自動生成: gen_tables.py。ONKEI-32 表。データ: KANJIDIC2 (C) EDRDG, CC BY-SA 4.0 */\n")
        f.write("#pragma once\n#include <stdint.h>\n#define ONKEI_N %d\n" % len(ent))
        f.write("static const uint32_t onkei_cp[ONKEI_N] = {%s};\n" % ",".join(str(c) for c, _ in ent))
        f.write("static const uint32_t onkei_code[ONKEI_N] = {%s};\n" % ",".join(str(k) for _, k in ent))
        f.write("static const uint16_t onkei_by_code[ONKEI_N] = {%s};\n" % ",".join(str(i) for i in by_code))
    return len(ent), len(ent) * 10

if __name__ == "__main__":
    jis_only = "--jis-only" in sys.argv
    table, kd, L1, L2 = build(jis_only)
    suffix = "_jis" if jis_only else ""
    json.dump(table, open(os.path.join(DATA, "onkei_kanji%s.json" % suffix), "w", encoding="utf-8"), ensure_ascii=False)
    n, b = write_c(table, os.path.join(HERE, "onkei_tables%s.h" % suffix))
    print("kanji=%d  C表 entries=%d  bytes(配列)=%d" % (len(table), n, b))
