# -*- coding: utf-8 -*-
"""ラウンド8: ナギ用データ（ナギ8・区切りは7bと同じ）（話者タグ・「 を他の単位に含めず、「」⏎Ｎ「」だけを区切りの1単位にする）。Tatoeba（CC BY 2.0 FR）＋ルール生成ナギ6（2倍）。
- 字の語彙 = これまでの 6,697字 ＋ 新データで3回以上出る未収録の字（〜 など）。ONKEI v2.1 で符号化（未収録の字も欄が決まる）
- かたまり単位 3,000個（新データから選ぶ）、埋め込みは位置ごとの欄の和（prep_chunk_r5.py と同じ作り方）
出力: runs/r10/data_nagi.npz, runs/r10/vocab_added.txt"""
import os, sys, bz2, random, collections, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import train_charlm as base, onkei21 as v21
DATA = os.path.join(HERE, "..", "data"); N = 3000
B = dict(np.load(os.path.join(HERE, "runs", "r7", "data.npz"))); old = list(B["vocab"])
R = random.Random(1)
tat = [l.split("\t", 2)[-1].strip() for l in bz2.open(os.path.join(DATA, "tatoeba", "jpn_sentences.tsv.bz2"), "rt", encoding="utf-8").read().splitlines()]
tat = [s for s in tat if 2 <= len(s) <= 60]; R.shuffle(tat)
pairs = open(os.path.join(DATA, "nagi8", "train.txt"), encoding="utf-8").read().strip("\n").split("\n")
pairs = ["%s\n%s\n" % (pairs[i], pairs[i + 1]) for i in range(0, len(pairs) - 1, 2)]; R.shuffle(pairs)
nt = len(tat) // 20; np_ = len(pairs) // 20
items_tr = ["「%s」\n" % s for s in tat[nt:]] + pairs[np_:] * 2; R.shuffle(items_tr)
items_te = ["「%s」\n" % s for s in tat[:nt]] + pairs[:np_]; R.shuffle(items_te)
tr_s, te_s = "".join(items_tr), "".join(items_te)
cnt = collections.Counter(tr_s); oldset = set(old)
added = sorted(c for c, n in cnt.items() if n >= 3 and c not in oldset)
vocab = sorted(oldset | set(added)); cid = {c: i for i, c in enumerate(vocab)}; Q = cid["?"]
open(os.path.join(HERE, "runs", "r12", "vocab_added.txt"), "w", encoding="utf-8").write(" ".join(added))
idx, rows = base.field_index("v21", vocab)
assert len(np.unique(idx, axis=0)) == len(vocab), "欄の組が重なる字がある"
V = len(vocab)
tr = np.array([cid.get(c, Q) for c in tr_s], np.int64); te = np.array([cid.get(c, Q) for c in te_s], np.int64)
nl = cid["\n"]; cands = []
for L in (2, 3, 4):
    key = np.zeros(len(tr) - L + 1, np.int64); ok = np.ones(len(tr) - L + 1, bool)
    for j in range(L):
        seg = tr[j:len(tr) - L + 1 + j]; key = key * V + seg; ok &= seg != nl
    u, c = np.unique(key[ok], return_counts=True); k_ = c >= 30
    for k, n in zip(u[k_].tolist(), c[k_].tolist()):
        ids = []
        for _ in range(L): ids.append(k % V); k //= V
        cands.append((n * (L - 1), tuple(ids[::-1])))
TAGS = set(cid[c] for c in ('Ｕ', 'Ｎ', '「') if c in cid)
cands = [x for x in cands if not (set(x[1]) & TAGS)]   # ラウンド7: 話者タグと「は単位にくっつけない（区切りのずれをなくす）
cands.sort(reverse=True); SEP = tuple(cid[c] for c in "」\nＮ「")   # ラウンド7b: 区切り「」⏎Ｎ「」を1単位に固定（返事の頭とはくっつかず、直近の窓に入力の中身が3単位残る）
chunks = [SEP] + [t for _, t in cands[:N - 1]]
cmap = {t: V + i for i, t in enumerate(chunks)}
def tok(seq):
    out, i, n, s = [], 0, len(seq), seq.tolist()
    while i < n:
        for L in (4, 3, 2):
            if i + L <= n and tuple(s[i:i + L]) in cmap: out.append(cmap[tuple(s[i:i + L])]); i += L; break
        else: out.append(s[i]); i += 1
    return np.array(out, np.int32)
LM = 4; PAD = 570 * LM
cidx = np.full((V + len(chunks), 8 * LM), PAD, np.int64); cidx[:V, :8] = idx
for t, j in cmap.items():
    for p, ch in enumerate(t): cidx[j, 8 * p:8 * p + 8] = idx[ch] + 570 * p
cvocab = vocab + ["".join(vocab[i] for i in t) for t in chunks]
held_old = set(c for c, h in zip(old, B["is_held"]) if h)
is_held = np.array([t in held_old for t in cvocab])
codes = np.array([v21.encode(c) for c in vocab], np.int64)
chunk_chars = np.full((len(cvocab), 4), -1, np.int32); chunk_chars[:V, 0] = np.arange(V)
for t, j in cmap.items(): chunk_chars[j, :len(t)] = t
D = dict(tr=tok(tr), te=tok(te), idx=cidx, rows=PAD + 1, vocab=np.array(cvocab), is_held=is_held, codes=codes, n_chars=V,
         tok_len=np.array([1] * V + [len(t) for t in chunks], np.int32), chunk_chars=chunk_chars)
np.savez_compressed(os.path.join(HERE, "runs", "r12", "data_nagi.npz"), **D)
print("added chars", len(added), "".join(added[:60]), "| V chars", V, "tokens", len(cvocab), "train tokens", len(D["tr"]), "chars", len(tr), "test chars", len(te))
print("top chunks:", " ".join(cvocab[V:V + 50]))
