# -*- coding: utf-8 -*-
"""ラウンド14: 表記ゆれの穴さがし。各意図のユーザー文テンプレートを別の種で展開→ to_kana / to_kanji で書き換え→学習データに無い文だけ残し、
モデル（int8 擬似量子化）の意図を見る。使い方: scan_kana_r14.py <gen_script> <pt> [out.json]"""
import os, sys, json, re, zlib, random, collections
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from kana_r14 import to_kana, to_kanji
gen, pt = sys.argv[1], sys.argv[2]
src = open(os.path.join(HERE, gen), encoding="utf-8").read(); src = src[:src.index("txt = ")]
g = {"__file__": os.path.join(HERE, gen), "__name__": "gen"}; exec(src, g); data = g["data"]
INT = sorted(set(i for _, _, i in data)); REP = sorted(set(r for _, r, _ in data)); TRAIN = set(u for u, _, _ in data)
norm = g["norm"]; TRN = set(norm(u) for u in TRAIN); WITH = g["WITH"]; BAN = g["BAN"]
T = {k: v for k, v in g["U"].items()}
for k, (us, _) in g["FEEL"].items(): T.setdefault("feeling", []).extend(us)
for k, us in g["W_U"].items(): T.setdefault("weather", []).extend(us)
for k, (us, _) in g["TEMP"].items(): T["weather"].extend(us)
for k, us in g["U13"].items(): T.setdefault(k, []).extend(us)
R = random.Random(20261216)
def ex(t):
    while "{" in t: t = re.sub(r"\{([^{}]*)\}", lambda m: R.choice(m.group(1).split("|")), t, count=1)
    return t
cases = []
for intent, ts in T.items():
    seen = set()
    for t in ts:
        for _ in range(40):
            base = ex(t)
            for kind, f in (("kana", to_kana), ("kanji", to_kanji)):
                v = f(base)
                if v == base or norm(v) in TRN or norm(v) in BAN or v in seen or any(w in v for w in WITH): continue
                seen.add(v); cases.append(dict(prompt=v, base=base, kind=kind, intent=intent))
def q8(w):
    s = np.maximum(np.abs(w).max(1, keepdims=True), 1e-8) / 127; return (np.clip(np.round(w / s), -127, 127) * s).astype(np.float32)
def feats(s):
    s = "^" + s + "$"; return [zlib.crc32(("g" + s[i:i + n]).encode()) % 4096 for n in (1, 2, 3) for i in range(len(s) - n + 1)]
sd = {k: v.numpy() for k, v in torch.load(pt, map_location="cpu", weights_only=True).items()}
E, Iw, bI = q8(sd["E.weight"]), q8(sd["hi.weight"]), sd["hi.bias"]
by = collections.defaultdict(lambda: [0, 0]); bad = []
for c in cases:
    p = INT[int((Iw @ E[feats(c["prompt"])].mean(0) + bI).argmax())]; c["pred"] = p
    k = (c["intent"], c["kind"]); by[k][1] += 1
    if p == c["intent"]: by[k][0] += 1
    else: bad.append(c)
tot = sum(v[1] for v in by.values()); okn = sum(v[0] for v in by.values())
print("cases", tot, "acc", round(okn / tot, 3), "to_unknown", sum(c["pred"] == "unknown" for c in bad))
for k in sorted(by): print(" ", k, by[k][0], "/", by[k][1])
for c in bad[:60]: print("  x", c["intent"], "->", c["pred"], c["prompt"])
for p in ["つかれた", "疲れた", "つかれちゃった", "もうつかれたよ", "ねむい", "今日は寒いね", "キミは誰？", "何ができるの？", "hello"]:
    print("  probe", p, INT[int((Iw @ E[feats(p)].mean(0) + bI).argmax())])
if len(sys.argv) > 3: json.dump(dict(acc=okn / tot, n=tot, by={"%s/%s" % k: v for k, v in by.items()}, bad=bad), open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
