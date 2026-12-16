# -*- coding: utf-8 -*-
"""ONKEI v2.1 テスト: 往復・一意性・C照合ベクトル・v1/v2/v2.1 類似度比較"""
import os, sys, random, statistics, bisect, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "charcode"))
import onkei as v1, onkei2 as v2, onkei21 as v21, gen_tables2
VERS = (("v1", v1), ("v2", v2), ("v2.1", v21))
L1, L2 = gen_tables2.jis_sets(); J = L1 + L2
kana = [chr(c) for c in list(range(0x3041, 0x3097)) + list(range(0x309D, 0x309F)) + list(range(0x30A1, 0x30FB)) + list(range(0x30FC, 0x30FF)) + list(range(0xFF66, 0xFF9E))]
suites = {"かな": kana, "JIS第1水準": L1, "JIS第2水準": L2, "ASCII": [chr(c) for c in range(128)],
          "全角英数記号": [chr(c) for c in range(0xFF01, 0xFF5F)],
          "約物・絵文字ほか": list("、。「」『』・ー〜…々〆〇　゛゜ﾞﾟ｡｢｣､･") + ["😀", "🍣", "ゟ", "ヿ", "\u3099", "𠮷", "é", "한"],
          "KANJIDIC2全漢字": list(v21.kanji_table())}
seen = {}; allok = True
print("== v2.1 往復テスト")
for name, chars in suites.items():
    ok = sum(v21.decode(v21.encode(c)) == c for c in chars); allok &= ok == len(chars)
    print("  %-14s %6d字 往復OK %6d (%.1f%%)" % (name, len(chars), ok, 100.0 * ok / len(chars)))
    for c in chars:
        k = v21.encode(c); assert seen.setdefault(k, c) == c, ("衝突", c, seen[k])
print("  一意性: %d字 衝突0" % len(seen))
dis = collections.Counter(v21.fields(v21.encode(c))["dis"] for c in J)
print("  JIS漢字 DIS分布:", dict(sorted(dis.items())), "DIS=0: %.1f%%" % (100.0 * dis[0] / len(J)))
with open(os.path.join(HERE, "..", "data", "onkei21_vectors.tsv"), "w") as f:
    for code, c in sorted(seen.items(), key=lambda kv: ord(kv[1])):
        if not (code >> 24 == 0 and (code >> 22) & 3 == 2): f.write("%x %x\n" % (ord(c), code))
rng = random.Random(0); rp = [rng.sample(J, 2) for _ in range(20000)]
base = {n: sorted(m.dist(m.encode(a), m.encode(b)) for a, b in rp) for n, m in VERS}
def pct(n, d): return 100.0 - 100.0 * bisect.bisect_left(base[n], d) / len(base[n])
print("\n== 類似度（距離 / ランダムJIS漢字ペアより近い割合）")
pairs = [("あ", "ア"), ("か", "が"), ("は", "ば"), ("木", "林"), ("林", "森"), ("木", "森"), ("持", "待"), ("持", "特"), ("持", "時"),
         ("海", "河"), ("語", "誤"), ("清", "晴"), ("晴", "精"), ("河", "何"), ("江", "紅"), ("銅", "胴"), ("持", "じ"), ("木", "き"), ("何", "か")]
for a, b in pairs:
    row = []
    for n, m in VERS:
        d = m.dist(m.encode(a), m.encode(b)); kk = a in v1.kanji_table() and b in v1.kanji_table()
        row.append("%s %5.2f%s" % (n, d, (" (%5.1f%%)" % pct(n, d)) if kk else ""))
    print("  %s-%s  %s" % (a, b, "  ".join(row)))
series = {"寺": "持待特時詩侍", "青": "清晴請精静情", "可": "河何荷歌", "工": "江紅功攻空", "同": "銅胴洞筒", "反": "坂板版販飯", "包": "抱泡胞砲飽", "交": "校効郊較絞"}
print("\n== 音符系列（系列内の平均距離 → ランダムペアより近い割合）")
summ = collections.defaultdict(list)
for ph, cs in series.items():
    row = []
    for n, m in VERS:
        ds = statistics.mean(m.dist(m.encode(a), m.encode(b)) for i, a in enumerate(cs) for b in cs[i + 1:])
        row.append("%s %.1f%%" % (n, pct(n, ds))); summ[n].append(pct(n, ds))
    print("  %s系 %-8s %s" % (ph, cs, "  ".join(row)))
print("  平均: " + "  ".join("%s %.1f%%" % (n, statistics.mean(v)) for n, v in summ.items()))
def nearest(m, ch, k=6):
    c = m.encode(ch); return "".join(sorted((x for x in J if x != ch), key=lambda x: m.dist(c, m.encode(x)))[:k])
print("\n== 最近傍（JIS漢字）")
for ch in "持晴語海森何":
    print("  %s  " % ch + "  ".join("%s:%s" % (n, nearest(m, ch)) for n, m in VERS))
sys.exit(0 if allok else 1)
