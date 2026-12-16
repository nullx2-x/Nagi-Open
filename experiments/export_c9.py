# -*- coding: utf-8 -*-
"""ラウンド9: W2I8=1 で W2 を int8（行ごとの尺度）にできる版。ラウンド8: ナギ最小モデル＋入力の要約帯（4本目の帯を Ｕ で0に戻し、ユーザーの発話の間だけ積んで返事の間は凍結）。埋め込み12bit（ema・入力は欄だけ・出力 factb・三値QAT）を整数推論に書き出し、
numpy の整数参照と C の一致を確かめる。単位の埋め込み = Σ_位置p Σ_欄 Tin[欄(code(字p)) + 570p]（空き位置は PAD 行を8回）。
C には単位→字（最大4字, int16）と字→ONKEI コード（uint32）だけを持たせ、欄の番号はその場で計算する。
使い方: ../pyenv/bin/python export_c6.py runs/r10/nagi_f_factb_qat.pt runs/r10/data_nagi.npz N 出力先 帯(1,2,4,7)"""
import sys, os, math, json, time
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__))
sd = torch.load(sys.argv[1], map_location="cpu", weights_only=True); g = lambda k: sd[k].double().numpy()
D = np.load(sys.argv[2]); N = int(sys.argv[3]); out = os.path.join(HERE, sys.argv[4]); BANDS = [int(x) for x in sys.argv[5].split(",")]; SB = int(sys.argv[6]) if len(sys.argv) > 6 else 0   # 要約帯の減衰 2^-SB（0 なら要約帯なし）
os.makedirs(out, exist_ok=True)
idx = D["idx"]; vocab = list(D["vocab"]); TFLAG = np.array([(1 if 'Ｕ' in t else 0) | (2 if '\n' in t else 0) for t in vocab], np.uint8); Vt = len(vocab); Vc = int(D["n_chars"]); te = D["te"].astype(np.int64)[:N]
seen = np.zeros(Vt, bool); seen[np.unique(D["tr"])] = True
Tin, W1, b1, W2, b2, Tout, fb = g("ein.T"), g("W1.weight"), g("W1.bias"), g("W2.weight"), g("W2.bias"), g("eout.T"), g("fb")
cb = g("cb") * seen
def tern(w):
    th = 0.7 * np.abs(w).mean(1, keepdims=True); m = np.abs(w) > th
    al = (np.abs(w) * m).sum(1, keepdims=True) / np.maximum(m.sum(1, keepdims=True), 1)
    return (np.sign(w) * m).astype(np.int8), al[:, 0]
W2I8 = os.environ.get("W2I8") == "1"
def i8(w):
    sc = np.maximum(np.abs(w).max(1), 1e-8) / 127; return np.clip(np.round(w / sc[:, None]), -127, 127).astype(np.int8), sc
q1, a1 = tern(W1); q2, a2 = i8(W2) if W2I8 else tern(W2); DIN = Tin.shape[1]
TOKS = None
def feats_of(X):     # X: N×DIN（int でも float でも）。帯は浮動小数なら厳密、整数ならシフト
    n = len(X); F = np.zeros((n, 8, DIN), X.dtype); H = np.zeros((4, DIN), X.dtype)
    isint = X.dtype.kind == "i"; f = 0
    for t in range(n):
        if SB:
            fl = TFLAG[TOKS[t]]
            if fl & 1: H[3] = 0; f = 1
            elif fl & 2: f = 0
        for j, k in enumerate(BANDS):
            if SB and j == 3:
                if not f: continue
                k = SB
            if isint: H[j] += ((X[t] << 8) - H[j]) >> k
            else: H[j] += (X[t] - H[j]) * 2.0 ** -k
        for j in range(4):
            if t - j >= 0: F[t, j] = X[t - j]
        F[t, 4:] = (H >> 8) if isint else H
    return F.reshape(n, -1)
# 浮動小数（三値重み）の参照
E = Tin[idx].sum(1); EO = Tout[idx].sum(1); bias = fb[idx].sum(1) + cb
TOKS = te; Ff = feats_of(E[te]); hf = np.clip(Ff @ (q1 * a1[:, None]).T + b1, -1, 1); zf = hf @ (q2 * a2[:, None]).T + b2
def lp_from(lgfn):
    lp = np.zeros(N - 1)
    for s in range(0, N - 1, 512):
        e = min(N - 1, s + 512); lg = lgfn(s, e); yy = te[s + 1:e + 1]
        m = lg.max(1, keepdims=True); lp[s:e] = (m[:, 0] + np.log(np.exp(lg - m).sum(1)) - lg[np.arange(e - s), yy]) / math.log(2)
    return lp
lp_f = lp_from(lambda s, e: zf[s:e] @ EO.T + bias)
EB = int(os.environ.get("EB", "12")); SH = 24
se = np.abs(Tin).max() / (2 ** (EB - 1) - 1); Tin_q = np.round(Tin / se).astype(np.int64)
sh = 1 / 127; sz = np.percentile(np.abs(zf), 99.99) / 127; so = np.abs(Tout).max() / 127; Tout_q = np.round(Tout / so).astype(np.int64)
M1 = np.round(a1 * se / sh * 2.0 ** SH).astype(np.int64); B1 = np.round(b1 / sh * 2.0 ** SH).astype(np.int64)
M2 = np.round(a2 * sh / sz * 2.0 ** SH).astype(np.int64); B2 = np.round(b2 / sz * 2.0 ** SH).astype(np.int64)
FB = np.round(fb / (so * sz)).astype(np.int64); CB = np.round(cb / (so * sz)).astype(np.int64)
imm = lambda A, B: np.rint(A.astype(np.float64) @ B.astype(np.float64)).astype(np.int64)
Xi = Tin_q[idx].sum(1)[te]; Fi = feats_of(Xi)
h = np.clip((imm(Fi, q1.T) * M1 + B1) >> SH, -127, 127); zi = np.clip((imm(h, q2.T) * M2 + B2) >> SH, -127, 127)
lp_i = np.zeros(N - 1); tgt = np.zeros(N - 1, np.int32); amax = np.zeros(N - 1, np.int32)
for s in range(0, N - 1, 256):
    e = min(N - 1, s + 256); sc = imm(zi[s:e], Tout_q.T) + FB; L = sc[:, idx].sum(2) + CB; yy = te[s + 1:e + 1]
    tgt[s:e] = L[np.arange(e - s), yy]; amax[s:e] = L.argmax(1)
    lg = L * (so * sz); m = lg.max(1, keepdims=True); lp_i[s:e] = (m[:, 0] + np.log(np.exp(lg - m).sum(1)) - lg[np.arange(e - s), yy]) / math.log(2)
tl = D["tok_len"]
rep = dict(N_tokens=N, bits_per_char_float_tern=float(lp_f.sum() / tl[te[1:]].sum()), bits_per_char_int=float(lp_i.sum() / tl[te[1:]].sum()), scales=dict(se=se, sz=sz, so=so), emb_bits=EB, sband=SB, w2int8=W2I8, req_shift=SH, max_abs_X=int(np.abs(Xi).max()))
print(json.dumps(rep))
def carr(name, a, ty): a = np.asarray(a).reshape(-1); return "static const %s %s[%d] = {%s};\n" % (ty, name, len(a), ",".join(str(int(v)) for v in a))
def pack(q):
    r, cc = q.shape; p = np.zeros((r, cc // 4), np.uint8)
    for t in range(4): v = q[:, t::4]; p |= (np.where(v == 1, 1, np.where(v == -1, 2, 0)).astype(np.uint8) << (2 * t))
    return p
cc = D["chunk_chars"].copy(); cc[cc < 0] = -1
cps = [ord(ch) for ch in vocab[:Vc]]; assert cps == sorted(cps)
with open(os.path.join(out, "model9.h"), "w") as f:
    f.write("/* export_c9.py が生成: ナギ・かたまり単位・三値 */\n#define VT %d\n#define VC %d\n#define ROWS %d\n#define PADROW %d\n#define CB_T %s\n#define REQ_SH %d\n#define TIN_T %s\n" % (Vt, Vc, Tin.shape[0], Tin.shape[0] - 1, "int16_t" if np.abs(CB).max() < 32767 else "int32_t", SH, "int16_t" if EB > 8 else "int8_t"))
    f.write("static const int BK[4] = {%s};\n#define SBAND %d\n" % (",".join(map(str, BANDS)), SB)); f.write(carr("TFLAG", TFLAG, "uint8_t"))
    f.write(carr("CODES", D["codes"].astype(np.uint32), "uint32_t") + carr("CHUNK", cc.astype(np.int16), "int16_t") + carr("VOCAB_CP", cps, "uint32_t"))
    f.write(carr("TIN", Tin_q, "int16_t" if EB > 8 else "int8_t") + carr("Q1", pack(q1), "uint8_t") + carr("M1", M1, "int64_t") + carr("B1", B1, "int64_t") + (carr("Q2I", q2, "int8_t") + "#define W2I8 1\n" if W2I8 else carr("Q2", pack(q2), "uint8_t")) + carr("M2", M2, "int64_t") + carr("B2", B2, "int64_t"))
    f.write(carr("TOUT", Tout_q, "int8_t") + carr("FB", FB, "int32_t") + carr("CB", CB, "CB_T"))
    f.write("#define VOCAB_Q %d\n#define VOCAB_NL %d\nstatic const double LOGIT_SCALE = %.17g;\n" % (vocab.index("?"), vocab.index("\n"), so * sz))
te.astype(np.int32).tofile(os.path.join(out, "te.bin")); tgt.tofile(os.path.join(out, "ref_tgt.bin")); amax.tofile(os.path.join(out, "ref_amax.bin"))
json.dump(rep, open(os.path.join(out, "export_report.json"), "w"), indent=1)
