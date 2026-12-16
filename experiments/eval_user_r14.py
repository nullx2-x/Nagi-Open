# -*- coding: utf-8 -*-
"""ラウンド14 補助評価（r13 版にユーザー文と表記ゆれの例を追加）: (1) ユーザー実機テストの文（15個）の 意図・最上位の返事・温度0.7上位20での聞き返し/各意図の確率
(2) 凍結 OLD52/NEW61 の最上位（greedy）での採点（サンプリングの揺れのない補助指標）。int8 擬似量子化の重み。
使い方: eval_user_r13.py <gen_script> <data_dir> <pt> [...]"""
import os, sys, json, re, zlib, collections
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
gen, ddir = sys.argv[1], sys.argv[2]
src = open(os.path.join(HERE, gen), encoding="utf-8").read(); src = src[:src.index("txt = ")]
g = {"__file__": os.path.join(HERE, gen), "__name__": "gen"}; exec(src, g); data = g["data"]
INT = sorted(set(i for _, _, i in data)); REP = sorted(set(r for _, r, _ in data))
RI = collections.defaultdict(collections.Counter)
for _, r, i in data: RI[r][i] += 1
RINT = [RI[r].most_common(1)[0][0] for r in REP]
def feats(s):
    s = "^" + s + "$"; return [zlib.crc32(("g" + s[i:i + n]).encode()) % 4096 for n in (1, 2, 3) for i in range(len(s) - n + 1)]
ev = open(os.path.join(HERE, "eval_intent_r10.py"), encoding="utf-8").read()
okg = {"re": re, "json": json}; exec(ev[ev.index("FOODS = ["):ev.index("uniq = {}")], okg); ok = okg["ok"]
def load(set_):
    T = json.load(open(os.path.join(ROOT, "data", "nagi6", "test_prompts.json"), encoding="utf-8"))
    if set_ == "new": T = dict(test=json.load(open(os.path.join(ROOT, "data", "nagi7", "heldout_new.json"), encoding="utf-8"))["items"])
    u = {}
    for t in T["test"]: u.setdefault((t["prompt"], t["intent"], json.dumps(t["slots"], ensure_ascii=False)), t)
    return list(u.values())
USER = ["おはよう", "こんばんは", "ありがとう", "うれしい！", "ゲームしたい", "おなかすいた", "またね", "ねむい", "今日は寒いね", "ああああ", "キミは誰？", "何ができるの？", "hello", "こんにちは", "つかれた", "疲れた", "つかれちゃった", "いいいい", "名前は？", "なまえは？", "しごとがつらい", "あめがふってる"]
def q8(w):
    s = np.maximum(np.abs(w).max(1, keepdims=True), 1e-8) / 127; return (np.clip(np.round(w / s), -127, 127) * s).astype(np.float32)
for pt in sys.argv[3:]:
    sd = {k: v.numpy() for k, v in torch.load(pt, map_location="cpu", weights_only=True).items()}
    E, Rw, Iw = q8(sd["E.weight"]), q8(sd["hr.weight"]), q8(sd["hi.weight"]); bR, bI = sd["hr.bias"], sd["hi.bias"]
    def fwd(p):
        h = E[feats(p)].mean(0); return Rw @ h + bR, Iw @ h + bI
    print("###", pt)
    for set_ in ("old", "new"):
        tests = load(set_); sc = {"all": [], "ex": [], "unk": []}
        for t in tests:
            rl, _ = fwd(t["prompt"]); b = ok(t, REP[int(rl.argmax())]); sc["all"].append(b); sc["unk" if t["intent"] == "unknown" else "ex"].append(b)
        print(set_, "greedy all/ex/unk", round(np.mean(sc["all"]), 3), round(np.mean(sc["ex"]), 3), round(np.mean(sc["unk"]), 3))
    for p in USER:
        rl, il = fwd(p); top = np.argsort(-rl)[:20]; pr = np.exp((rl[top] - rl[top[0]]) / 0.7); pr /= pr.sum()
        mass = collections.Counter()
        for k, q in zip(top, pr): mass[RINT[k]] += q
        m = ", ".join(f"{k}:{v:.2f}" for k, v in mass.most_common(3))
        print(f"{p}\t{INT[int(il.argmax())]}\t#{int(rl.argmax())} {REP[int(rl.argmax())]}\t[{m}]")
