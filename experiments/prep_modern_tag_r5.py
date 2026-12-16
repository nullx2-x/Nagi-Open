# -*- coding: utf-8 -*-
"""ラウンド5（話者タグ版）: ユーザー行に Ｕ、ナギの行に Ｎ を付け、ナギの対話を3倍に増やす。 現代語の学習データ = Tatoeba の日本語文（CC BY 2.0 FR）を「…」の行に + ルール生成のナギ対話。字の語彙はラウンド2〜4と同じ（無い字は ? に）
出力: runs/r9/data_modern.npz（tr/te を差し替え。te は Tatoeba とナギの各5%）と、ナギだけのテスト runs/r9/nagi_test.txt"""
import os, bz2, random, numpy as np, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "..", "data")
D = dict(np.load(os.path.join(HERE, "runs", "r7", "data.npz"))); vocab = list(D["vocab"]); cid = {c: i for i, c in enumerate(vocab)}; Q = cid["?"]
tat = [l.split("\t", 2)[-1] for l in bz2.open(os.path.join(DATA, "tatoeba", "jpn_sentences.tsv.bz2"), "rt", encoding="utf-8").read().splitlines()]
tat = [s.strip() for s in tat if 2 <= len(s.strip()) <= 60]
nag = open(os.path.join(DATA, "nagi", "nagi_dialogues.txt"), encoding="utf-8").read().split("」\n「")
pairs = open(os.path.join(DATA, "nagi", "nagi_dialogues.txt"), encoding="utf-8").read().strip("\n").split("\n")
pairs = ["Ｕ%s\nＮ%s\n" % (pairs[i], pairs[i + 1]) for i in range(0, len(pairs) - 1, 2)]
R = random.Random(1); R.shuffle(tat); R.shuffle(pairs)
def split(xs): n = len(xs) // 20; return xs[n:], xs[:n]
ttr, tte = split(tat); ntr, nte = split(pairs)
def mix(t, n):
    items = ["「%s」\n" % s for s in t] + n * (3 if n is ntr else 1); R.shuffle(items); return "".join(items)
oov = [0, 0]
def ids(s):
    out = []
    for ch in s:
        i = cid.get(ch)
        if i is None: i = cid.get(unicodedata.normalize("NFKC", ch), Q); oov[0] += i == Q
        out.append(i)
    oov[1] += len(s); return np.array(out, np.int32)
tr_s, te_s = mix(ttr, ntr), mix(tte, nte)
D["tr"], D["te"] = ids(tr_s), ids(te_s)
np.savez_compressed(os.path.join(HERE, "runs", "r9", "data_modern_tag.npz"), **D)
open(os.path.join(HERE, "runs", "r9", "tatoeba_test_tag.txt"), "w", encoding="utf-8").write("".join("「%s」\n" % t for t in tte))
open(os.path.join(HERE, "runs", "r9", "nagi_test_tag.txt"), "w", encoding="utf-8").write("".join(nte))
print("tatoeba", len(ttr), len(tte), "nagi pairs", len(ntr), len(nte), "train chars", len(D["tr"]), "test", len(D["te"]), "oov rate %.4f" % (oov[0] / oov[1]))
