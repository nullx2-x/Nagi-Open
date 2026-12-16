# -*- coding: utf-8 -*-
"""
ONKEI v2 出力方向のプロトタイプ（モデル → 文字）。標準ライブラリのみ。
STATUS: 実装済み・模擬ロジット（正解＋ガウス雑音）でだけ検証。実モデルではまだ試していない。

考え方:
  - モデルは 4096字の一括ソフトマックスではなく、ビット欄ごとの小さなヘッドを出す:
      F1 上位8bit(部首/0=非漢字) 256 | F2 部品(または非漢字の下位欄) 256 | F3 配置 4 | F4 第2モーラ 4 | F5 DIS 8 | F6 P(読み) 512
    → 合計 1,040 ロジット（13,597字を一括で出すより約13倍少ない）
  - デコードは「有効コードのトライ」で制約する: 各欄で、それまでの欄と両立する値だけを候補にする
    → 存在しないコードは絶対に出ない。ビーム探索で欄の対数確率の和を最大化する
"""
import math, random, bisect

FIELDS = [("top", 24, 8), ("mid", 16, 8), ("lay", 14, 2), ("m2", 12, 2), ("p", 0, 9), ("dis", 9, 3)]   # (名前, シフト, 幅) デコード順

def split(code): return tuple((code >> s) & ((1 << w) - 1) for _, s, w in FIELDS)
def join(vals):
    c = 0
    for (_, s, w), v in zip(FIELDS, vals): c |= v << s
    return c

class Trie:
    def __init__(self, codes):
        self.root = {}
        for c in codes:
            node = self.root
            for v in split(c): node = node.setdefault(v, {})
    def children(self, prefix):
        node = self.root
        for v in prefix: node = node[v]
        return list(node.keys())

def log_softmax(xs):
    m = max(xs); s = math.log(sum(math.exp(x - m) for x in xs)); return [x - m - s for x in xs]

def decode_unconstrained(logits):
    return join([max(range(len(l)), key=l.__getitem__) for l in logits])

def decode_beam(logits, trie, beam=4):
    lps = [log_softmax(l) for l in logits]
    hyps = [((), 0.0)]
    for fi in range(len(FIELDS)):
        nxt = []
        for pre, sc in hyps:
            for v in trie.children(pre): nxt.append((pre + (v,), sc + lps[fi][v]))
        nxt.sort(key=lambda h: -h[1]); hyps = nxt[:beam]
    return join(hyps[0][0])

def simulate(codes, n=400, sigma=1.0, signal=3.0, seed=0):
    """正解欄に +signal、全ロジットに N(0, sigma) の雑音を乗せた『模擬モデル出力』で比べる"""
    rng = random.Random(seed); trie = Trie(codes); valid = set(codes)
    res = {"unconstrained_acc": 0, "unconstrained_invalid": 0, "greedy_acc": 0, "beam4_acc": 0}
    for _ in range(n):
        tgt = rng.choice(codes); tv = split(tgt)
        logits = [[rng.gauss(0, sigma) + (signal if v == tv[i] else 0.0) for v in range(1 << w)] for i, (_, _, w) in enumerate(FIELDS)]
        u = decode_unconstrained(logits)
        res["unconstrained_acc"] += u == tgt; res["unconstrained_invalid"] += u not in valid
        res["greedy_acc"] += decode_beam(logits, trie, 1) == tgt
        res["beam4_acc"] += decode_beam(logits, trie, 4) == tgt
    return {k: round(100.0 * v / n, 1) for k, v in res.items()}

N_LOGITS = sum(1 << w for _, _, w in FIELDS)
