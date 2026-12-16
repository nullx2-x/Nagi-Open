# -*- coding: utf-8 -*-
"""ONKEI v2 テスト: 往復・一意性・C照合ベクトル・v1/v2 類似度比較・音符系列・出力方向プロトタイプ"""
import os, sys, random, statistics, bisect, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "charcode"))
import onkei as v1, onkei2 as v2, onkei2_output as out, gen_tables2

L1, L2 = gen_tables2.jis_sets(); J = L1 + L2
kana = [chr(c) for c in list(range(0x3041, 0x3097)) + list(range(0x309D, 0x309F)) + list(range(0x30A1, 0x30FB)) + list(range(0x30FC, 0x30FF)) + list(range(0xFF66, 0xFF9E))]
suites = {"かな": kana, "JIS第1水準": L1, "JIS第2水準": L2, "ASCII": [chr(c) for c in range(128)],
          "全角英数記号": [chr(c) for c in range(0xFF01, 0xFF5F)],
          "約物・絵文字ほか": list("、。「」『』・ー〜…々〆〇　゛゜ﾞﾟ｡｢｣､･") + ["😀", "🍣", "ゟ", "ヿ", "\u3099", "𠮷", "é", "한"],
          "KANJIDIC2全漢字": list(v2.kanji_table())}
seen = {}; allok = True
print("== v2 往復テスト")
for name, chars in suites.items():
    ok = sum(v2.decode(v2.encode(c)) == c for c in chars); allok &= ok == len(chars)
    print("  %-14s %6d字 往復OK %6d (%.1f%%)" % (name, len(chars), ok, 100.0 * ok / len(chars)))
    for c in chars:
        k = v2.encode(c); assert seen.setdefault(k, c) == c, ("衝突", c, seen[k])
print("  一意性: %d字 衝突0" % len(seen))
dis = collections.Counter(v2.fields(v2.encode(c))["dis"] for c in J)
print("  JIS漢字 DIS分布:", dict(sorted(dis.items())), "DIS=0: %.1f%%" % (100.0 * dis[0] / len(J)))
with open(os.path.join(HERE, "..", "data", "onkei2_vectors.tsv"), "w") as f:
    for code, c in sorted(seen.items(), key=lambda kv: ord(kv[1])):
        if not (code >> 24 == 0 and (code >> 22) & 3 == 2): f.write("%x %x\n" % (ord(c), code))

print("\n== 類似度 v1 vs v2（距離 / ランダムなJIS漢字ペアより近い割合）")
rng = random.Random(0); rp = [rng.sample(J, 2) for _ in range(20000)]
base = {}
for name, m in (("v1", v1), ("v2", v2)):
    base[name] = sorted(m.dist(m.encode(a), m.encode(b)) for a, b in rp)
def pct(name, d): return 100.0 - 100.0 * bisect.bisect_left(base[name], d) / len(base[name])
print("  基準: ランダム漢字ペアの平均距離 v1=%.2f v2=%.2f" % (statistics.mean(base["v1"]), statistics.mean(base["v2"])))
pairs = [("あ", "ア"), ("あ", "ぁ"), ("か", "が"), ("は", "ば"), ("じ", "ぢ"), ("木", "林"), ("林", "森"), ("木", "森"), ("持", "待"),
         ("持", "特"), ("持", "時"), ("海", "河"), ("語", "誤"), ("清", "晴"), ("晴", "精"), ("河", "何"), ("江", "紅"), ("銅", "胴"), ("持", "じ"), ("木", "き")]
print("  %-6s %13s %13s" % ("ペア", "v1", "v2"))
for a, b in pairs:
    d1, d2 = v1.dist(v1.encode(a), v1.encode(b)), v2.dist(v2.encode(a), v2.encode(b))
    k = all(len(x) == 1 and x in v1.kanji_table() for x in (a, b))
    print("  %s-%s   %5.2f%s   %5.2f%s" % (a, b, d1, (" (%5.1f%%)" % pct("v1", d1)) if k else "", d2, (" (%5.1f%%)" % pct("v2", d2)) if k else ""))
series = {"寺": "持待特時詩侍", "青": "清晴請精静情", "可": "河何荷歌", "工": "江紅功攻空", "同": "銅胴洞筒", "反": "坂板版販飯"}
print("\n== 音符系列（系列内の平均距離 → ランダムペアより近い割合）")
for ph, cs in series.items():
    row = []
    for name, m in (("v1", v1), ("v2", v2)):
        ds = [m.dist(m.encode(a), m.encode(b)) for i, a in enumerate(cs) for b in cs[i + 1:]]
        row.append("%s %.2f (%.1f%%)" % (name, statistics.mean(ds), pct(name, statistics.mean(ds))))
    print("  %s系 %-8s %s" % (ph, cs, "  ".join(row)))
def nearest(m, ch, k=6):
    c = m.encode(ch); return "".join(sorted((x for x in J if x != ch), key=lambda x: m.dist(c, m.encode(x)))[:k])
print("\n== 最近傍（JIS漢字）")
for ch in "持晴語海森":
    print("  %s  v1: %s   v2: %s" % (ch, nearest(v1, ch), nearest(v2, ch)))
print("\n== 読みの選び方 v1→v2")
for ch in "木森日月生行持海":
    f1, f2 = v1.fields(v1.encode(ch)), v2.fields(v2.encode(ch))
    print("  %s  v1:%s  v2:%s" % (ch, v1.explain(ch).split("'音': ")[1].rstrip("}"), v2.explain(ch).split("'音': ")[1].rstrip("}")))

print("\n== 出力方向プロトタイプ（JIS漢字＋かな、模擬ロジット300件）  ロジット数 %d（一括なら %d）" % (out.N_LOGITS, len(seen)))
codes = [v2.encode(c) for c in J + kana]
for sig in (1.0, 1.5, 2.0):
    print("  雑音σ=%.1f:" % sig, out.simulate(codes, n=300, sigma=sig))
sys.exit(0 if allok else 1)
