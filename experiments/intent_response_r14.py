# ラウンド14（nagi14）: intent_response_r13.py と同じ学習・評価、データだけ gen_nagi_r14.py（表記ゆれ追加）。出力 runs/n14
# -*- coding: utf-8 -*-
"""ラウンド13: intent_response_r12.py と同じ学習・評価を gen_nagi_r13.py のデータで行う（実機テスト反映）。以下 r12 の説明: ラウンド12（R12-A）: Codex（development host）の提案「理解・判断・発話を分離」の最初の実験。
文字の自己回帰生成をやめ、発話全体を文字1〜3gram（ハッシュ）＋任意で ONKEI 特徴の埋め込み加算（fastText 型、64次元）で表し、
(a) 返事の候補（学習データのナギの返事、ユニーク）を softmax で選ぶ頭、(b) 意図13種の頭、を同時に学習する。
時間・親密度は選んだ返事に後から規則 tone()（gen_5ax_r10.py と同じ）で掛ける → 中身は挨拶の前に確定している。
- 教師: data/nagi8/train.txt の (ユーザー, ナギの返事) と、生成器 gen_nagi_r13.py を同じ種で動かして得た意図ラベル（ok() は使わない）
- 評価: eval_intent_r10.py と同じ ok() と凍結 OLD52/NEW61、各3サンプル、温度0.7・上位20、seed 固定、選別なし
使い方: intent_response_r12.py --name A --onkei 0|1 --dim 64 --buckets 4096 --epochs 8 --seed 0"""
import os, sys, json, re, random, argparse, zlib, collections, time
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
p = argparse.ArgumentParser(); p.add_argument("--name", default="A"); p.add_argument("--onkei", type=int, default=0); p.add_argument("--dim", type=int, default=64)
p.add_argument("--buckets", type=int, default=4096); p.add_argument("--epochs", type=int, default=8); p.add_argument("--seed", type=int, default=0); p.add_argument("--wint", type=float, default=1.0)
c = p.parse_args(); torch.manual_seed(c.seed); np.random.seed(c.seed)
torch.set_num_threads(2); OUT = os.path.join(HERE, "runs", "n14"); os.makedirs(OUT, exist_ok=True)
# --- 意図ラベル: 生成器を同じ種で再実行し data を取り出す（ファイルは書かない）
src = open(os.path.join(HERE, "gen_nagi_r14.py"), encoding="utf-8").read(); src = src[:src.index("txt = ")]
g = {"__file__": os.path.join(HERE, "gen_nagi_r14.py"), "__name__": "gen"}; exec(src, g); data = g["data"]
txt = "".join("Ｕ「%s」\nＮ「%s」\n" % (u, r) for u, r, _ in data)
assert txt == open(os.path.join(ROOT, "data", "nagi14", "train.txt"), encoding="utf-8").read(), "再生成が train.txt と一致しない"
INT = sorted(set(i for _, _, i in data)); iid = {k: n for n, k in enumerate(INT)}
REP = sorted(set(r for _, r, _ in data)); rid = {k: n for n, k in enumerate(REP)}
# --- 特徴
OK = {}
if c.onkei:
    for l in open(os.path.join(ROOT, "data", "onkei21_vectors.tsv"), encoding="utf-8"):
        a = l.split()
        if len(a) >= 2: OK[chr(int(a[0], 16))] = a[1]
def feats(s):
    s = "^" + s + "$"; f = []
    for n in (1, 2, 3):
        for i in range(len(s) - n + 1): f.append("g" + s[i:i + n])
    if c.onkei:
        for ch in s:
            v = OK.get(ch)
            if v: v = v.rjust(6, "0"); f += ["o0" + v[:2], "o1" + v[2:4], "o2" + v[4:6], "o3" + v[:4]]
    return [zlib.crc32(x.encode()) % c.buckets for x in f]
# --- 学習/検証の分割（ユニークなユーザー発話単位、5%）
uniqU = sorted(set(u for u, _, _ in data)); R = random.Random(c.seed); R.shuffle(uniqU); va = set(uniqU[:len(uniqU) // 20])
tr = [(u, r, i) for u, r, i in data if u not in va]; vd = [(u, r, i) for u, r, i in data if u in va]
def batchify(rows):
    F = [feats(u) for u, _, _ in rows]; off = np.cumsum([0] + [len(x) for x in F[:-1]])
    return torch.tensor([x for y in F for x in y]), torch.tensor(off), torch.tensor([rid[r] for _, r, _ in rows]), torch.tensor([iid[i] for _, _, i in rows])
class Net(torch.nn.Module):
    def __init__(s):
        super().__init__(); s.E = torch.nn.EmbeddingBag(c.buckets, c.dim, mode="mean"); s.hr = torch.nn.Linear(c.dim, len(REP)); s.hi = torch.nn.Linear(c.dim, len(INT))
    def forward(s, x, o): h = s.E(x, o); return s.hr(h), s.hi(h)
net = Net(); opt = torch.optim.Adam(net.parameters(), 3e-3); t0 = time.time()
BS = 256; log = []
for ep in range(c.epochs):
    R.shuffle(tr); net.train()
    for b in range(0, len(tr), BS):
        x, o, yr, yi = batchify(tr[b:b + BS]); lr_, li_ = net(x, o)
        loss = torch.nn.functional.cross_entropy(lr_, yr) + c.wint * torch.nn.functional.cross_entropy(li_, yi)
        opt.zero_grad(); loss.backward(); opt.step()
    net.eval()
    with torch.no_grad():
        x, o, yr, yi = batchify(vd); lr_, li_ = net(x, o)
        e = dict(ep=ep, val_rep_nll=round(torch.nn.functional.cross_entropy(lr_, yr).item(), 4), val_intent_acc=round((li_.argmax(1) == yi).float().mean().item(), 4), sec=round(time.time() - t0, 1))
    log.append(e); print(e, flush=True)
# --- int8 化（行ごと尺度）した重みでも評価
def q8(w):
    s = w.abs().amax(1, keepdim=True).clamp(min=1e-8) / 127; return (torch.round(w / s).clamp(-127, 127) * s)
netq = Net(); netq.load_state_dict(net.state_dict())
with torch.no_grad():
    netq.E.weight.copy_(q8(netq.E.weight)); netq.hr.weight.copy_(q8(netq.hr.weight)); netq.hi.weight.copy_(q8(netq.hi.weight))
nbytes = c.buckets * c.dim + (len(REP) + len(INT)) * (c.dim + 4) + (c.buckets + len(REP) + len(INT)) * 4
# --- 凍結評価
ev = open(os.path.join(HERE, "eval_intent_r10.py"), encoding="utf-8").read()
okg = {"re": re, "json": json}; exec(ev[ev.index("FOODS = ["):ev.index("uniq = {}")], okg); ok = okg["ok"]
def tone(r, n, gap, first):   # gen_5ax_r10.py と同じ
    if first and gap == 2: r = "久しぶり！" + r
    elif first and gap == 1: r = "おかえり！" + r
    if n < 3: r = r.replace("！", "。").replace("〜", "")
    elif n >= 8: r = r + "あなたと話すの、楽しいな！"
    return r
def load(set_):
    T = json.load(open(os.path.join(ROOT, "data", "nagi6", "test_prompts.json"), encoding="utf-8"))
    if set_ == "new": T = dict(test=json.load(open(os.path.join(ROOT, "data", "nagi7", "heldout_new.json"), encoding="utf-8"))["items"])
    u = {}
    for t in T["test"]: u.setdefault((t["prompt"], t["intent"], json.dumps(t["slots"], ensure_ascii=False)), t)
    return list(u.values())
COND = {"free_g1n5": (5, 1, True), "mid_g0n5": (5, 0, False), "free_g2n2": (2, 2, True), "free_g2n10": (10, 2, True), "free_g0n0": (0, 0, True)}
res = dict(name=c.name, args=vars(c), n_pairs=len(data), n_train=len(tr), n_val=len(vd), n_replies=len(REP), n_intents=len(INT), weight_bytes_int8=nbytes, log=log)
def run_eval(model, tag):
    out = {}
    for set_ in ("old", "new"):
        tests = load(set_); x, o, _, _ = batchify([(t["prompt"], REP[0], INT[0]) for t in tests])
        with torch.no_grad(): lr_, li_ = model(x, o)
        pred_int = [INT[k] for k in li_.argmax(1).tolist()]
        ia = sum(p == t["intent"] for p, t in zip(pred_int, tests)) / len(tests)
        G = torch.Generator().manual_seed(1234); samp = []
        for k in range(len(tests)):
            l = lr_[k] / 0.7; v, ix = l.topk(20); pr = torch.softmax(v, 0)
            samp.append([REP[ix[torch.multinomial(pr, 1, generator=G)].item()] for _ in range(3)])
        for cn, (n, gap, first) in COND.items():
            sc = {"all": [], "ex": [], "unk": []}; raw = []
            for t, ss in zip(tests, samp):
                for s in ss:
                    rr = tone(s, n, gap, first); b = ok(t, rr); sc["all"].append(b); sc["unk" if t["intent"] == "unknown" else "ex"].append(b)
                raw.append([t["prompt"], tone(ss[0], n, gap, first)])
            out[f"{set_}_{cn}"] = dict(all=round(np.mean(sc["all"]), 3), ex_unknown=round(np.mean(sc["ex"]), 3), unknown=round(np.mean(sc["unk"]), 3), raw_every10=raw[::10])
        FB = set(r for _, r, i in data if i == "unknown")
        kn = [s in FB for t, ss in zip(tests, samp) if t["intent"] != "unknown" for s in ss]
        out[f"{set_}_known_to_fallback"] = round(float(np.mean(kn)), 3)
        out[f"{set_}_samples"] = [[t["prompt"], t["intent"], p, ss] for t, p, ss in zip(tests, pred_int, samp)]
        out[f"{set_}_intent_acc"] = round(ia, 3)
        out[f"{set_}_intent_confusions"] = collections.Counter(f"{t['intent']}->{p}" for p, t in zip(pred_int, tests) if p != t["intent"]).most_common(12)
    res[tag] = out
run_eval(net, "fp32"); run_eval(netq, "int8")
json.dump(res, open(os.path.join(OUT, f"{c.name}.json"), "w"), ensure_ascii=False, indent=1)
torch.save(net.state_dict(), os.path.join(OUT, f"{c.name}.pt"))
for tag in ("fp32", "int8"):
    r = res[tag]; print(tag, "bytes", nbytes, {k: (v if not isinstance(v, dict) else (v["all"], v["ex_unknown"], v["unknown"])) for k, v in r.items() if "confusions" not in k and "samples" not in k})
