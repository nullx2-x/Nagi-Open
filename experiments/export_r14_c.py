# -*- coding: utf-8 -*-
"""ラウンド14: R14 C64s0（gen_nagi_r14.py のデータ、intent_response_r14.py）を export_r12_c.py と同じ形式で esp/nagi14/main/model12.h に書き出す。参照 JSON にユーザー実機テストの文（set=user）も入れる。以下 r12 の説明: R12-A (A64) を C/ESP32-S3 向けに書き出す（PyTorch の weights_only=True でローカルの重みを読み込む）。
int8 行ごと尺度は intent_response_r12.py の q8 と同じ（s = max|w|/127, round, clamp ±127）。
出力: esp/nagi12/main/model12.h, experiments/runs/r12a/A64_cref.json（numpy float32 の参照: 意図 argmax・返事 top20・ロジット）"""
import os, sys, json, zlib, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
DIM, BUCKETS = 64, 4096
src = open(os.path.join(HERE, "gen_nagi_r14.py"), encoding="utf-8").read(); src = src[:src.index("txt = ")]
g = {"__file__": os.path.join(HERE, "gen_nagi_r14.py"), "__name__": "gen"}; exec(src, g); data = g["data"]
txt = "".join("Ｕ「%s」\nＮ「%s」\n" % (u, r) for u, r, _ in data)
assert txt == open(os.path.join(ROOT, "data", "nagi14", "train.txt"), encoding="utf-8").read()
INT = sorted(set(i for _, _, i in data)); REP = sorted(set(r for _, r, _ in data))
def feats(s):
    s = "^" + s + "$"; f = []
    for n in (1, 2, 3):
        for i in range(len(s) - n + 1): f.append("g" + s[i:i + n])
    return [zlib.crc32(x.encode()) % BUCKETS for x in f]
# --- .pt 読み込み
def load_pt(path):
    """Load local tensor-only state dictionaries; never use arbitrary pickle."""
    import torch
    sd = torch.load(path, map_location="cpu", weights_only=True)
    required = ("E.weight", "hr.weight", "hi.weight", "hr.bias", "hi.bias")
    if not isinstance(sd, dict) or any(k not in sd or not isinstance(sd[k], torch.Tensor) for k in required):
        raise ValueError("Invalid tensor-only checkpoint")
    return {k: sd[k].detach().cpu().numpy().astype(np.float32) for k in required}

sd = load_pt(os.path.join(HERE, "runs", "n14", "C64s0.pt"))
def q8i(w):
    s = (np.maximum(np.abs(w).max(1), 1e-8) / 127).astype(np.float32); q = np.clip(np.round(w / s[:, None]), -127, 127)
    return q.astype(np.int8), s
qE, sE = q8i(sd["E.weight"]); qR, sR = q8i(sd["hr.weight"]); qI, sI = q8i(sd["hi.weight"])
bR, bI = sd["hr.bias"].astype(np.float32), sd["hi.bias"].astype(np.float32)
assert qE.shape == (BUCKETS, DIM) and qR.shape == (len(REP), DIM) and qI.shape == (len(INT), DIM)
FB = sorted(set(REP.index(r) for _, r, i in data if i == "unknown"))
def carr(name, typ, vals, per=24):
    L = [f"static const {typ} {name}[{len(vals)}] = {{"]
    for k in range(0, len(vals), per): L.append(",".join(vals[k:k + per]) + ",")
    L.append("};"); return "\n".join(L)
def cs(s): return '"' + "".join(f"\\x{b:02x}" for b in s.encode("utf-8")) + '"'
def fl(x): return np.format_float_scientific(np.float32(x), unique=True) + "f"
H = ["/* 自動生成: experiments/export_r14_c.py（R14 C64s0, nagi14, int8 行ごと尺度）。手で編集しない */", "#pragma once", "#include <stdint.h>",
     f"#define M12_DIM {DIM}", f"#define M12_BUCKETS {BUCKETS}", f"#define M12_NREP {len(REP)}", f"#define M12_NINT {len(INT)}", f"#define M12_NFB {len(FB)}",
     carr("M12_E", "int8_t", [str(int(v)) for v in qE.flatten()], 64), carr("M12_sE", "float", [fl(v) for v in sE], 8),
     carr("M12_R", "int8_t", [str(int(v)) for v in qR.flatten()], 64), carr("M12_sR", "float", [fl(v) for v in sR], 8), carr("M12_bR", "float", [fl(v) for v in bR], 8),
     carr("M12_I", "int8_t", [str(int(v)) for v in qI.flatten()], 64), carr("M12_sI", "float", [fl(v) for v in sI], 8), carr("M12_bI", "float", [fl(v) for v in bI], 8),
     carr("M12_FB", "uint16_t", [str(v) for v in FB], 32),
     "static const char *const M12_REP[M12_NREP] = {\n" + ",\n".join(cs(r) for r in REP) + "};",
     "static const char *const M12_INT[M12_NINT] = {" + ",".join(cs(i) for i in INT) + "};"]
outd = os.path.join(ROOT, "esp", "nagi14", "main"); os.makedirs(outd, exist_ok=True)
open(os.path.join(outd, "model12.h"), "w", encoding="utf-8").write("\n".join(H) + "\n")
# --- 参照（numpy float32、netq と同じ: 重み = q*s, EmbeddingBag mean, Linear）
Ef = qE.astype(np.float32) * sE[:, None]; Rf = qR.astype(np.float32) * sR[:, None]; If = qI.astype(np.float32) * sI[:, None]
def load(set_):
    T = json.load(open(os.path.join(ROOT, "data", "nagi6", "test_prompts.json"), encoding="utf-8"))
    if set_ == "new": T = dict(test=json.load(open(os.path.join(ROOT, "data", "nagi7", "heldout_new.json"), encoding="utf-8"))["items"])
    u = {}
    for t in T["test"]: u.setdefault((t["prompt"], t["intent"], json.dumps(t["slots"], ensure_ascii=False)), t)
    return list(u.values())
run = json.load(open(os.path.join(HERE, "runs", "n14", "C64s0.json"), encoding="utf-8"))
ref = []; agree = collections.Counter()
for set_ in ("old", "new"):
    tests = load(set_); S = run["int8"][f"{set_}_samples"]; assert len(S) == len(tests)
    for t, s in zip(tests, S):
        b = feats(t["prompt"]); h = Ef[b].mean(0, dtype=np.float32)
        rl = Rf @ h + bR; il = If @ h + bI; top = np.argsort(-rl, kind="stable")[:20]
        pint = int(il.argmax()); agree[set_ + "_intent_same_as_torch_run"] += INT[pint] == s[2]
        agree[set_ + "_samples_in_top20"] += all(REP.index(x) in set(top.tolist()) for x in s[3])
        ref.append(dict(set=set_, prompt=t["prompt"], intent=t["intent"], buckets=b, pint=pint, top20=top.tolist(), rlog=rl.tolist(), ilog=il.tolist()))
USER = ["おはよう", "こんばんは", "ありがとう", "うれしい！", "ゲームしたい", "おなかすいた", "またね", "ねむい", "今日は寒いね", "ああああ", "キミは誰？", "何ができるの？", "hello", "こんにちは", "いいいい", "？？？", "ーーー", "ww", "あ", "雨", "つかれた", "疲れた", "つかれちゃった", "名前は？", "なまえは？", "しごとがつらい", "あめがふってる", "/help"]
for p in USER:
    b = feats(p); h = Ef[b].mean(0, dtype=np.float32); rl = Rf @ h + bR; il = If @ h + bI; top = np.argsort(-rl, kind="stable")[:20]
    ref.append(dict(set="user", prompt=p, intent=None, buckets=b, pint=int(il.argmax()), top20=top.tolist(), rlog=rl.tolist(), ilog=il.tolist()))
json.dump(dict(rep=REP, intents=INT, items=ref), open(os.path.join(HERE, "runs", "n14", "C64s0_cref.json"), "w"), ensure_ascii=False)
print("rep", len(REP), "int", len(INT), "fb", len(FB), "items", len(ref), dict(agree))
print("weight bytes int8:", qE.nbytes + qR.nbytes + qI.nbytes, "+ scales/bias", 4 * (len(sE) + len(sR) + len(sI) + len(bR) + len(bI)))
