# -*- coding: utf-8 -*-
"""
TSUMUGI (紡) reference inference core -- pure Python, stdlib only.
STATUS: 設計どおりの参照実装。乱数重みでのスモークテストのみ（学習済み重みなし・507SH実機未検証）。
目的: 数値仕様の「正」をPythonで持ち、C版(tsumugi.c)/ESP32版をこれと一致させる。

要点:
  - 入力: トークナイザ無し。Unicodeコードポイント1文字=1ステップ。
          かな → 「五十音グリッド」因子(モーラ/行/段/修飾/字種)の和。ひらがなとカタカナは同じ因子を共有。
          その他 → 2本のハッシュ埋め込み + 字種埋め込み（語彙外の文字も必ず入る）。
  - 重み: 三値 {-1,0,+1} + 行ごとの2のべき乗スケール(シフト量)。推論中の乗算はゲート1か所だけ。
  - 中核: シフト減衰の多時定数リカレンス h += (x - h) >> k （KVキャッシュ無し・状態は固定長）。
  - 出力: 閉じた文字コードブック(例4096字)を 64グループ×64字 の2段ソフトマックスで。
"""
import math, random, struct, unicodedata

# ---------------------------------------------------------------- 文字エンコード
GOJUON = "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん"
SMALL = {"ぁ":"あ","ぃ":"い","ぅ":"う","ぇ":"え","ぉ":"お","っ":"つ","ゃ":"や","ゅ":"ゆ","ょ":"よ","ゎ":"わ"}
SC_ASCII, SC_HIRA, SC_KATA, SC_KANJI, SC_JPUNCT, SC_FULLW, SC_OTHER, SC_CTRL = range(8)
N_MORA, N_ROW, N_COL, N_MOD, N_SCRIPT = len(GOJUON), 10, 5, 4, 8   # MOD: 0=なし 1=濁点 2=半濁点 3=小書き

def script_of(cp):
    if cp < 0x20: return SC_CTRL
    if cp < 0x80: return SC_ASCII
    if 0x3041 <= cp <= 0x309F: return SC_HIRA
    if 0x30A0 <= cp <= 0x30FF: return SC_KATA
    if 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF: return SC_KANJI
    if 0x3000 <= cp <= 0x303F: return SC_JPUNCT
    if 0xFF00 <= cp <= 0xFFEF: return SC_FULLW
    return SC_OTHER

def kana_factors(ch):
    """かな1字 → (mora, row, col, mod) / かなでなければ None。カタカナはひらがなに畳む。"""
    cp = ord(ch)
    if 0x30A1 <= cp <= 0x30F6: ch = chr(cp - 0x60)
    mod = 0
    if ch in SMALL: ch, mod = SMALL[ch], 3
    d = unicodedata.normalize("NFD", ch)
    if len(d) == 2:
        mod = 1 if ord(d[1]) == 0x3099 else 2 if ord(d[1]) == 0x309A else mod
        ch = d[0]
    i = GOJUON.find(ch)
    if i < 0: return None
    return i, min(i // 5, N_ROW - 1), i % 5, mod

def h32(x, seed):
    # 32bit整数ハッシュ（xorshift-multiply）。C版と同一。
    x = (x ^ seed) & 0xFFFFFFFF
    x = ((x ^ (x >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
    x = ((x ^ (x >> 15)) * 0x846CA68B) & 0xFFFFFFFF
    return x ^ (x >> 16)

# ---------------------------------------------------------------- 三値重み
def pack_trits(ws):
    """[-1,0,1]* → bytes (5trit/byte, 1.6bit/重み)。フラッシュ格納形式。"""
    out = bytearray()
    for i in range(0, len(ws), 5):
        v = 0
        for t in reversed(ws[i:i+5] + [0] * (5 - len(ws[i:i+5]))):
            v = v * 3 + (t + 1)
        out.append(v)
    return bytes(out)

def unpack_trits(b, n):
    ws = []
    for v in b:
        for _ in range(5):
            ws.append(v % 3 - 1); v //= 3
    return ws[:n]

class TernaryLinear:
    """y_int8 = clamp((Σ_{w=+1} x - Σ_{w=-1} x) >> shift_row)。乗算なし。"""
    def __init__(self, n_in, n_out, rng, density=0.6):
        self.n_in, self.n_out = n_in, n_out
        self.pos, self.neg = [], []
        for _ in range(n_out):
            row = [(rng.random() < density) * rng.choice((-1, 1)) for _ in range(n_in)]
            self.pos.append([j for j, w in enumerate(row) if w == 1])
            self.neg.append([j for j, w in enumerate(row) if w == -1])
        fan = max(1, int(n_in * density))
        self.shift = [max(0, int(round(math.log2(math.sqrt(fan))))) for _ in range(n_out)]
    def __call__(self, x):
        y = []
        for r in range(self.n_out):
            acc = 0
            for j in self.pos[r]: acc += x[j]
            for j in self.neg[r]: acc -= x[j]
            y.append(clamp8(acc >> self.shift[r]))
        return y

def clamp8(v): return -127 if v < -127 else 127 if v > 127 else v

def shift_norm(x, target=32):
    """整数RMS近似: 平均絶対値が target 付近になるよう2のべき乗でスケール。"""
    m = sum(abs(v) for v in x) // max(1, len(x))
    if m == 0: return list(x)
    s = int(round(math.log2(target / m)))
    return [clamp8(v << s) if s >= 0 else clamp8(v >> -s) for v in x]

# ---------------------------------------------------------------- TSUMUGI ブロック
BAND_SHIFTS = (1, 3, 6, 9)   # 減衰 1-2^-k ≒ 0.5 / 0.875 / 0.984 / 0.998（文字・語・文・段落の時間スケール）

class TsumugiBlock:
    def __init__(self, d, d_ff, rng):
        self.d = d
        self.w_u = TernaryLinear(d, d, rng)      # 書き込む内容
        self.w_g = TernaryLinear(d, d, rng)      # 書き込みゲート
        self.w_o = TernaryLinear(d, d, rng)      # 読み出し
        self.w_up = TernaryLinear(d, d_ff, rng)
        self.w_dn = TernaryLinear(d_ff, d, rng)
        self.band = [BAND_SHIFTS[i * len(BAND_SHIFTS) // d] for i in range(d)]
    def init_state(self): return [0] * self.d          # int16 相当
    def step(self, x, h):
        n = shift_norm(x)
        u, a = self.w_u(n), self.w_g(n)
        for i in range(self.d):
            g = 0 if a[i] < -64 else 128 if a[i] > 64 else a[i] + 64   # ハードシグモイド [0,128]
            v = (g * u[i]) >> 7                                        # 唯一の乗算
            h[i] += (v * 64 - h[i]) >> self.band[i]                    # シフト減衰リカレンス（h は x64 固定小数）
        o = [clamp8(v >> 6) for v in h]
        x = [clamp8(xi + yi) for xi, yi in zip(x, self.w_o(o))]
        m = self.w_up(shift_norm(x))
        m = [(v * v) >> 7 if v > 0 else 0 for v in m]                  # ReLU²（整数）
        return [clamp8(xi + yi) for xi, yi in zip(x, self.w_dn(m))], h

class Tsumugi:
    def __init__(self, d=32, d_ff=96, n_layer=2, n_hash=512, codebook="", group=16, seed=0):
        rng = random.Random(seed)
        self.d, self.n_hash, self.group = d, n_hash, group
        emb = lambda n: [[rng.randint(-20, 20) for _ in range(d)] for _ in range(n)]   # 埋め込みは int8
        self.E_mora, self.E_row, self.E_col, self.E_mod = emb(N_MORA), emb(N_ROW), emb(N_COL), emb(N_MOD)
        self.E_script, self.E_hash, self.E_affect = emb(N_SCRIPT), emb(n_hash), emb(8)
        self.blocks = [TsumugiBlock(d, d_ff, rng) for _ in range(n_layer)]
        self.codebook = list(dict.fromkeys(codebook))
        n_grp = (len(self.codebook) + group - 1) // group
        self.head_grp = TernaryLinear(d, n_grp, rng)
        self.head_in = [TernaryLinear(d, group, rng) for _ in range(n_grp)]
    def embed(self, ch, affect_id=0):
        cp = ord(ch)
        vecs = [self.E_script[script_of(cp)], self.E_affect[affect_id]]
        kf = kana_factors(ch)
        if kf:
            m, r, c, md = kf
            vecs += [self.E_mora[m], self.E_row[r], self.E_col[c], self.E_mod[md]]
        else:
            vecs += [self.E_hash[h32(cp, 0x9E37) % self.n_hash], self.E_hash[h32(cp, 0x85EB) % self.n_hash]]
        return [clamp8(sum(v[i] for v in vecs)) for i in range(self.d)]
    def init_state(self): return [b.init_state() for b in self.blocks]
    def step(self, ch, state, affect_id=0):
        x = self.embed(ch, affect_id)
        for b, h in zip(self.blocks, state):
            x, _ = b.step(x, h)
        return shift_norm(x)
    def sample(self, x, rng, temp=1.0):
        def pick(logits):
            mx = max(logits); ps = [math.exp((l - mx) / (16.0 * temp)) for l in logits]
            r, acc = rng.random() * sum(ps), 0.0
            for i, p in enumerate(ps):
                acc += p
                if acc >= r: return i
            return len(ps) - 1
        g = pick(self.head_grp(x))
        j = pick(self.head_in[g](x))       # 選ばれたグループの行列だけ計算
        idx = min(g * self.group + j, len(self.codebook) - 1)
        return self.codebook[idx]
    def generate(self, prompt, n=20, seed=1, affect_id=0):
        rng, st, x = random.Random(seed), self.init_state(), None
        for ch in prompt: x = self.step(ch, st, affect_id)
        out = []
        for _ in range(n):
            ch = self.sample(x, rng); out.append(ch)
            x = self.step(ch, st, affect_id)
        return "".join(out), st

def state_snapshot(state):
    """記憶 = 状態スナップショット。固定長バイト列（d*L*2 bytes）。"""
    return b"".join(struct.pack("<%dh" % len(h), *[max(-32768, min(32767, v)) for v in h]) for h in state)

def state_splice(state, snap, alpha_shift=2):
    """想起: 現在状態に保存状態を 1/2^alpha_shift だけ混ぜる（整数）。"""
    off = 0
    for h in state:
        vs = struct.unpack_from("<%dh" % len(h), snap, off); off += 2 * len(h)
        for i in range(len(h)): h[i] += (vs[i] - h[i]) >> alpha_shift

if __name__ == "__main__":
    cb = "、。！？ーあいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだでどばびぶべぼぱぴぷぺぽゃゅょっアイウエオカキクケコサシスセソタチツテトナニヌネノ私今日何好元気"
    assert unpack_trits(pack_trits([1, 0, -1, -1, 1, 0, 1]), 7) == [1, 0, -1, -1, 1, 0, 1]
    assert kana_factors("ガ")[0] == kana_factors("か")[0] and kana_factors("ガ")[3] == 1
    assert kana_factors("ゃ")[3] == 3 and kana_factors("漢") is None
    m = Tsumugi(codebook=cb)
    txt, st = m.generate("こんにちは", n=16)
    snap = state_snapshot(st); state_splice(st, snap)
    print("smoke OK (random weights => 意味のない出力):", repr(txt), "snapshot bytes:", len(snap))
