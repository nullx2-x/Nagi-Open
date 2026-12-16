# -*- coding: utf-8 -*-
"""ラウンド10: ナギの返事が入力の意図に合っているかを、キーワード規則で自動採点する（学習に使っていない言い回しの入力で）。
使い方: eval_intent_r7.py runs/X.json [--set old|new] [--n 3]（old=ラウンド6の52入力, new=ラウンド7で先に凍結した61入力）
- 採点: 意図ごとに「返事に含まれるべき語」の規則（あいさつは同じあいさつ語、天気は同じ天気語、食べ物を言われたらその食べ物 など）
- 偶然の水準: 学習データのナギの返事をランダムに当てた場合の得点も出す
- ラウンド5と同じ11個の入力に対する生の返事（選ばない）も保存"""
import sys, os, json, re, random, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
p = argparse.ArgumentParser(); p.add_argument("run"); p.add_argument("--n", type=int, default=3); p.add_argument("--temp", type=float, default=0.7); p.add_argument("--topk", type=int, default=20)
p.add_argument("--pt", default=None); p.add_argument("--tag", default=""); p.add_argument("--set", default="old")
c = p.parse_args()
T = json.load(open(os.path.join(HERE, "..", "data", "nagi6", "test_prompts.json"), encoding="utf-8"))
if c.set == "new":
    HN = json.load(open(os.path.join(HERE, "..", "data", "nagi7", "heldout_new.json"), encoding="utf-8")); T = dict(test=HN["items"], round5_prompts=T["round5_prompts"] + HN["extra_raw_prompts"])
FOODS = ["ラーメン", "カレー", "おにぎり", "パン", "うどん", "お寿司", "ハンバーグ", "オムライス", "ケーキ", "みかん", "焼きそば", "たこ焼き", "そば", "ピザ", "からあげ", "ぎょうざ"]
FEELKW = {"うれしい": "よかった|うれし", "さみしい": "そば|さみし|お話し", "眠い": "ねむ|寝|休", "疲れた": "おつかれ|休|がんば", "楽しい": "楽し|最高|調子", "悲しい": "つら|味方|聞く"}
def ok(t, r):
    i, sl = t["intent"], t["slots"]
    if i == "greeting": return sl["greet"] in r
    if i == "name": return bool(re.search("ナギだよ|わたしはナギ|ナギっていう|ナギって呼", r))
    if i == "hunger": return (sl["food"] in r) if sl.get("food") else bool(re.search("|".join(FOODS) + "|食べ|ごはん|腹ぺこ|お腹", r))
    if i == "work": return bool(re.search("大変|つら|無理|休|味方|がんば|うまくいかない日", r))
    if i == "weekend": return bool(re.search("週末|休みの日", r))
    if i == "weather": return sl["weather"] in r
    if i == "feeling": return bool(re.search(FEELKW[sl["feel"]], r))
    if i == "like": return "好き" in r
    if i == "game": return bool(re.search("遊|ゲーム|しりとり|やろう", r))
    if i == "book": return bool(re.search("本|読", r))
    if i == "thanks": return bool(re.search("どういたしまして|よかった|うれし|力になれ", r))
    if i == "bye": return bool(re.search("おやすみ|またね|バイバイ", r))
    if i == "unknown": return bool(re.search("難しい|わからない|教えて|言い方|勉強|なるほど", r))
uniq = {}
for t in T["test"]: uniq.setdefault((t["prompt"], t["intent"], json.dumps(t["slots"], ensure_ascii=False)), t)
tests = list(uniq.values())
def score(replies):   # replies: list of (test, reply)
    by = {}
    for t, r in replies: by.setdefault(t["intent"], []).append(ok(t, r))
    tot = [x for v in by.values() for x in v]
    return sum(tot) / len(tot), {k: round(sum(v) / len(v), 2) for k, v in sorted(by.items())}
if c.run == "random":   # 偶然の水準
    pairs = open(os.path.join(HERE, "..", "data", "nagi7" if c.set == "new" else "nagi6", "train.txt"), encoding="utf-8").read().strip("\n").split("\n")
    nag = [pairs[i + 1][2:-1] for i in range(0, len(pairs) - 1, 2)]; R = random.Random(0)
    s, by = score([(t, R.choice(nag)) for t in tests for _ in range(c.n)])
    print(json.dumps(dict(run="random", n_prompts=len(tests), score=s, by_intent=by), ensure_ascii=False)); sys.exit()
args = json.load(open(c.run))["args"]; argv = ["x"]
for k, v in args.items():
    if isinstance(v, bool):
        if v: argv.append("--" + k)
    elif k in ("init", "init_data", "device"): continue
    else: argv += ["--" + k, str(v)]
sys.argv = argv
src = open(os.path.join(HERE, "train_r10.py"), encoding="utf-8").read(); src = src[:src.index("opt = torch.optim")]
src = src.replace("if a.init:", "if False:")
g = {"__file__": os.path.join(HERE, "train_r10.py")}; exec(src, g)
torch, net, vocab = g["torch"], g["net"], g["vocab"]
net.load_state_dict(torch.load(c.pt or c.run.replace(".json", ".pt"), map_location="cpu")); net.eval()
tcid = {s: i for i, s in enumerate(vocab)}; tagged = "Ｕ" in tcid   # ラウンド8: 実行名に依らず、語彙に話者タグがあれば対話形式で渡す
def enc(t):
    out, i = [], 0
    while i < len(t):
        for L in (4, 3, 2, 1):
            if t[i:i + L] in tcid: out.append(tcid[t[i:i + L]]); i += L; break
        else: out.append(tcid["?"]); i += 1
    return out
QM = os.environ.get("QMODE") or None   # tern なら三値（C と同じ重み）で生成
START_MASK = torch.tensor([0.0 if t.startswith('Ｎ「') else -1e9 for t in vocab])
gen = torch.Generator().manual_seed(0)
@torch.no_grad()
def reply(prompt):
    BOUND = os.environ.get("BOUND") == "1" and tagged   # 1: 「Ｎ「」で止めず改行まで渡し、最初の単位は「Ｎ「」で始まる単位に限って選ばせる（学習時の区切りと揃える）
    s = "\n\n\n" + ("Ｕ" if tagged else "") + "「" + prompt + "」\n" + ("" if BOUND else ("Ｎ" if tagged else "") + "「")
    ids = enc(s); lg, st = net(torch.tensor([ids]), None, qmode=QM); hist = ids[-3:]; out = ""; first = True
    while len(out) < 80:
        l = lg[0, -1] / c.temp
        if BOUND and first: l = l + START_MASK
        v, ix = torch.topk(l, c.topk); nxt = int(ix[torch.multinomial(torch.softmax(v, -1), 1, generator=gen)])
        out += vocab[nxt][2:] if (BOUND and first) else vocab[nxt]; first = False
        if "\n" in out or "」" in out: break
        lg, st = net(torch.tensor([hist + [nxt]]), st, qmode=QM); hist = (hist + [nxt])[-3:]
    return out.split("」")[0].split("\n")[0]
res = [(t, reply(t["prompt"])) for t in tests for _ in range(c.n)]
s, by = score(res)
r5 = [dict(prompt=pr, replies=["「" + reply(pr) + "」" for _ in range(2)]) for pr in T["round5_prompts"]]
out = dict(run=c.run, pt=c.pt, n_prompts=len(tests), samples_per_prompt=c.n, score=s, by_intent=by, round5=r5, test_samples=[dict(intent=t["intent"], prompt=t["prompt"], reply=r, ok=ok(t, r)) for t, r in res])
json.dump(out, open(c.run.replace(".json", "_intent_%s%s.json" % (c.set, c.tag)), "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: out[k] for k in ("run", "pt", "n_prompts", "score", "by_intent")}, ensure_ascii=False))
for x in r5: print(x["prompt"], "→", " ／ ".join(x["replies"]))
