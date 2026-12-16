# -*- coding: utf-8 -*-
"""ONKEI-32 テスト: 往復・一意性・ビット統計・類似度デモ・ベクトル出力（C照合用）"""
import os, sys, json, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "charcode"))
import onkei, gen_tables

L1, L2 = gen_tables.jis_sets()
kana = [chr(c) for c in list(range(0x3041, 0x3097)) + list(range(0x309D, 0x309F)) + list(range(0x30A1, 0x30FB)) + list(range(0x30FC, 0x30FF)) + list(range(0xFF66, 0xFF9E))]
ascii_ = [chr(c) for c in range(0x00, 0x80)]
full = [chr(c) for c in range(0xFF01, 0xFF5F)]
misc = list("、。「」『』・ー〜…々〆〇　゛゜ﾞﾟ｡｢｣､･") + ["😀", "🍣", "ゟ", "ヿ", "\u3099", "𠮷", "é", "한"]
tab = onkei.kanji_table()
suites = {"かな(ひら・カタ・半角)": kana, "JIS第1水準漢字": L1, "JIS第2水準漢字": L2, "ASCII(0x00-0x7F)": ascii_,
          "全角英数記号": full, "約物・その他・絵文字": misc, "KANJIDIC2全漢字": list(tab)}
allcodes = {}
ok_all = True
for name, chars in suites.items():
    ok = sum(onkei.decode(onkei.encode(c)) == c for c in chars)
    classes = collections.Counter(onkei.fields(onkei.encode(c))["kind"] for c in chars)
    print("%-22s %5d字  往復OK %5d (%.1f%%)  クラス %s" % (name, len(chars), ok, 100.0 * ok / len(chars), dict(classes)))
    ok_all &= ok == len(chars)
    for c in chars:
        code = onkei.encode(c)
        assert allcodes.setdefault(code, c) == c, ("衝突", c, allcodes[code])
print("一意性: %d字 すべて別コード（衝突0）" % len(allcodes))

# ビット統計: 実際に使われているビット数
def used_bits(chars):
    codes = [onkei.encode(c) for c in chars]; m = 0
    for c in codes: m |= c
    return bin(m).count("1")
dis = collections.Counter(onkei.fields(onkei.encode(c))["dis"] for c in L1 + L2)
print("1文字=32bit固定。漢字の DIS(同音同形の通し番号) 分布(JIS):", dict(sorted(dis.items())), " DIS=0 の割合 %.1f%%" % (100.0 * dis[0] / len(L1 + L2)))

# C 照合用ベクトル
with open(os.path.join(HERE, "..", "data", "onkei_vectors.tsv"), "w") as f:
    for code, c in sorted(allcodes.items(), key=lambda kv: ord(kv[1])):
        if code >> 29 != 2: f.write("%x %x\n" % (ord(c), code))

# 類似度デモ
pairs = [("あ", "ア"), ("あ", "ぁ"), ("あ", "ｱ"), ("あ", "い"), ("あ", "か"), ("か", "が"), ("か", "き"), ("は", "ば"), ("ば", "ぱ"), ("ば", "ま"),
         ("じ", "ぢ"), ("お", "を"), ("し", "ち"), ("木", "林"), ("林", "森"), ("木", "森"), ("持", "待"), ("持", "時"), ("持", "じ"), ("木", "あ"), ("1", "１"), ("A", "a")]
print("\n距離（0=同一、小さいほど近い）")
for a, b in pairs: print("  %s-%s  %.2f" % (a, b, onkei.dist(onkei.encode(a), onkei.encode(b))))
def nearest(ch, pool, k=6):
    c = onkei.encode(ch)
    return [x for x in sorted(pool, key=lambda x: onkei.dist(c, onkei.encode(x))) if x != ch][:k]
print("\n近傍（JIS漢字から）")
for ch in "持森語海晴":
    print("  %s → %s" % (ch, " ".join(nearest(ch, L1 + L2))))
print("  あ → %s" % " ".join(nearest("あ", kana)))
print("  か → %s" % " ".join(nearest("か", kana)))
print("\n例")
for ch in "あアぁがを持待木林森ン、A😀": print(" ", onkei.explain(ch))
sys.exit(0 if ok_all else 1)
