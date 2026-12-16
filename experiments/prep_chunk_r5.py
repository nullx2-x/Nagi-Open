# -*- coding: utf-8 -*-
"""
ラウンド5: ONKEI と両立する「かたまり（2〜4字）」の単位を作る。
- 学習側で頻度の高い 2〜4字の並び（改行を含まない）を、出現数×(長さ−1)＝節約できる字数 の順に N 個えらぶ
- 字の単位はそのまま残す（未知の字も1字の単位で表せる）。最長一致で区切る
- かたまりの埋め込みは「位置ごとの欄の表」の和: 1字目の 8 欄＋2字目の 8 欄＋…（位置ごとに別の表、合計 570×4＋空き1 行）
  → 字の ONKEI コードからそのまま作れるので、かたまりごとの表なしでも未知の組み合わせを表せる
使い方: python3 prep_chunk_r5.py N  → runs/r9/data_chunk{N}.npz
"""
import sys, os, numpy as np, collections
HERE = os.path.dirname(os.path.abspath(__file__))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
D = dict(np.load(os.path.join(HERE, "runs", "r7", "data.npz"))); vocab = list(D["vocab"]); V = len(vocab)
tr, te, idx = D["tr"].astype(np.int64), D["te"].astype(np.int64), D["idx"]
nl = vocab.index("\n")
cands = []
for L in (2, 3, 4):
    key = np.zeros(len(tr) - L + 1, np.int64); ok = np.ones(len(tr) - L + 1, bool)
    for j in range(L):
        seg = tr[j:len(tr) - L + 1 + j]; key = key * V + seg; ok &= seg != nl
    u, c = np.unique(key[ok], return_counts=True)
    keep = c >= 30; u, c = u[keep], c[keep]
    for k, n in zip(u.tolist(), c.tolist()):
        ids = []
        for _ in range(L): ids.append(k % V); k //= V
        cands.append((n * (L - 1), tuple(ids[::-1]), n))
cands.sort(reverse=True)
chunks = [t for _, t, _ in cands[:N]]
cvocab = vocab + ["".join(vocab[i] for i in t) for t in chunks]
cmap = {t: V + i for i, t in enumerate(chunks)}
def tok(seq):
    out, i, n = [], 0, len(seq); s = seq.tolist()
    while i < n:
        for L in (4, 3, 2):
            if i + L <= n and tuple(s[i:i + L]) in cmap: out.append(cmap[tuple(s[i:i + L])]); i += L; break
        else: out.append(s[i]); i += 1
    return np.array(out, np.int32)
ttr, tte = tok(tr), tok(te)
LM = 4; PAD = 570 * LM
cidx = np.full((len(cvocab), 8 * LM), PAD, np.int64)
cidx[:V, :8] = idx
for t, j in cmap.items():
    for p, ch in enumerate(t): cidx[j, 8 * p: 8 * p + 8] = idx[ch] + 570 * p
tok_len = np.array([1] * V + [len(t) for t in chunks], np.int32)
is_held = np.r_[D["is_held"], np.zeros(len(chunks), bool)]
D.update(tr=ttr, te=tte, idx=cidx, rows=PAD + 1, vocab=np.array(cvocab), is_held=is_held, tok_len=tok_len)
np.savez_compressed(os.path.join(HERE, "runs", "r9", "data_chunk%d.npz" % N), **D)
print("chunks", len(chunks), "tokens/char train %.3f test %.3f" % (len(ttr) / len(tr), len(tte) / len(te)), "top:", " ".join(cvocab[V:V + 40]))
