# -*- coding: utf-8 -*-
"""
ONKEI-32（音形コード）参照実装 -- Python 標準ライブラリのみ。
1文字 → 32bit 整数。文字を「番号」ではなく「音（調音音声学）」と「形（部首・構造・画数）」の組み立てで表す。
STATUS: 実装済み。tests/test_charcode.py で往復テスト済み（箱上）。507SH/ESP32 実機は未検証。

ビット配置（MSB=31）:
  漢字   : [31]=1 | RAD 8 | LAY 2 | PA 4 | PB 4 | DIS 4 | P 9
  かな   : [31..29]=000 | SCR 2 | SML 1 | DIS 2 | 予約 15 | P 9
  記号   : [31..29]=001 | WID 1 | CAT 3 | VAL 8 | 予約 7 | DIS 2 | 予約 8    （ASCII・全角英数・日本語約物）
  退避   : [31..29]=010 | 予約 8 | CP 21                                    （絵文字ほか、どこにも当てはまらない文字）
  P(9bit, かなと漢字の読みで共通) = CONS 5 | PAL 1 | VOW 3
"""
import json, os

# ---------------------------------------------------------------- 音素（子音ID → 調音特徴）
# place: 0なし 1両唇 2歯茎 3歯茎硬口蓋 4硬口蓋 5軟口蓋 6声門 7唇歯/両唇軟口蓋
# manner: 0なし 1破裂 2摩擦 3破擦 4鼻 5接近 6はじき 7特殊モーラ
CONS = {  # id: (記号, place, manner, voice)
    0: ("∅", 0, 0, 0), 1: ("N", 0, 7, 1),
    2: ("k", 5, 1, 0), 3: ("g", 5, 1, 1), 4: ("s", 2, 2, 0), 5: ("z", 2, 2, 1),
    6: ("ɕ", 3, 2, 0), 7: ("ʑ", 3, 2, 1), 8: ("t", 2, 1, 0), 9: ("d", 2, 1, 1),
    10: ("ts", 2, 3, 0), 12: ("tɕ", 3, 3, 0), 14: ("p", 1, 1, 0), 15: ("b", 1, 1, 1),
    16: ("h", 6, 2, 0), 18: ("ç", 4, 2, 0), 20: ("ɸ", 1, 2, 0), 21: ("v", 7, 2, 1),
    22: ("n", 2, 4, 1), 23: ("ɲ", 3, 4, 1), 24: ("m", 1, 4, 1), 25: ("j", 4, 5, 1),
    26: ("ɾ", 2, 6, 1), 27: ("w", 7, 5, 1), 28: ("ː", 0, 7, 0), 30: ("ゝ", 0, 7, 0), 31: ("ゞ", 0, 7, 1),
}
VOW = {0: ("", 0, 0, 0), 1: ("a", 3, 0, 0), 2: ("i", 1, 1, 0), 3: ("u", 1, 0, 0), 4: ("e", 2, 1, 0), 5: ("o", 2, 0, 1)}  # (高さ1高〜3低, 前舌, 円唇)
VI = {"a": 1, "i": 2, "u": 3, "e": 4, "o": 5}

# ひらがな → (子音ID, 母音, 同音区別DIS)。表は「読みの事実」だけ。行と段の表ではなく、実際の発音で引く。
_K = {}
def _row(chars, cons, vowels="aiueo"):
    for ch, v, c in zip(chars, vowels, cons if isinstance(cons, list) else [cons] * 5):
        if ch != "_": _K[ch] = (c, VI[v], 0)
_row("あいうえお", 0); _row("かきくけこ", 2); _row("がぎぐげご", 3)
_row("さしすせそ", [4, 6, 4, 4, 4]); _row("ざじずぜぞ", [5, 7, 5, 5, 5])
_row("たちつてと", [8, 12, 10, 8, 8]); _row("だ__でど", 9)
_row("なにぬねの", [22, 23, 22, 22, 22]); _row("はひふへほ", [16, 18, 20, 16, 16])
_row("ばびぶべぼ", 15); _row("ぱぴぷぺぽ", 14); _row("まみむめも", 24)
_row("や_ゆ_よ", 25); _row("らりるれろ", 26)
_K.update({"ぢ": (7, 2, 1), "づ": (5, 3, 1),            # じ/ず と同音 → DIS=1
           "わ": (27, 1, 0), "ゐ": (27, 2, 0), "ゑ": (27, 4, 0), "を": (0, 5, 1),
           "ん": (1, 0, 0), "ゔ": (21, 3, 0),
           "ゝ": (30, 0, 0), "ゞ": (31, 0, 0), "ー": (28, 0, 0)})
SMALL = {"ぁ": "あ", "ぃ": "い", "ぅ": "う", "ぇ": "え", "ぉ": "お", "っ": "つ", "ゃ": "や", "ゅ": "ゆ",
         "ょ": "よ", "ゎ": "わ", "ゕ": "か", "ゖ": "け"}
KATA_EXTRA = {"ヷ": (21, 1, 1), "ヸ": (21, 2, 1), "ヹ": (21, 4, 1), "ヺ": (21, 5, 1)}   # va行（DIS=1でゔ系と区別）
HALF = "ｦｧｨｩｪｫｬｭｮｯｰｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ"
HALF_FULL = "ヲァィゥェォャュョッーアイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン"

def _kana_key(ch):
    """かな1字 → (script, small, cons, pal, vow, dis) または None"""
    scr = 0
    if ch in HALF: ch, scr = HALF_FULL[HALF.index(ch)], 2
    cp = ord(ch)
    if ch in KATA_EXTRA:
        c, v, d = KATA_EXTRA[ch]; return (1, 0, c, 0, v, d)
    if ch == "ー": return (1 if scr == 0 else scr, 0, 28, 0, 0, 0)
    if ch in "ヽヾ": return (1, 0, 30 if ch == "ヽ" else 31, 0, 0, 0)
    if 0x30A1 <= cp <= 0x30F6:
        ch = chr(cp - 0x60); scr = max(scr, 1)
    small = 0
    if ch in SMALL: ch, small = SMALL[ch], 1
    if ch not in _K: return None
    c, v, d = _K[ch]
    return (scr, small, c, 0, v, d)

def P(cons, pal, vow): return (cons << 4) | (pal << 3) | vow

# ---------------------------------------------------------------- 記号（ASCII・全角・約物）
# CAT: 0空白 1数字 2英大文字 3英小文字 4句読点 5括弧開 6括弧閉 7その他記号。VAL=カテゴリ内の値（数字なら0-9、英字なら0-25）
JP_PUNCT = {"、": (4, 0), "。": (4, 1), "，": (4, 2), "．": (4, 3), "・": (4, 4), "！": (4, 5), "？": (4, 6),
            "「": (5, 0), "」": (6, 0), "『": (5, 1), "』": (6, 1), "（": (5, 2), "）": (6, 2), "【": (5, 3), "】": (6, 3),
            "〈": (5, 4), "〉": (6, 4), "《": (5, 5), "》": (6, 5), "［": (5, 6), "］": (6, 6), "｛": (5, 7), "｝": (6, 7),
            "〔": (5, 8), "〕": (6, 8), "〜": (7, 0), "…": (7, 1), "‥": (7, 2), "々": (7, 3), "〆": (7, 4), "〇": (1, 10),
            "゛": (7, 5), "゜": (7, 6), "ﾞ": (7, 5), "ﾟ": (7, 6), "　": (0, 0), "｡": (4, 1), "｢": (5, 0), "｣": (6, 0), "､": (4, 0), "･": (4, 4)}
HALF_PUNCT = set("ﾞﾟ｡｢｣､･")
ASCII_PUNCT_OPEN, ASCII_PUNCT_CLOSE = "([{<", ")]}>"
ASCII_PUNCT = ",.!?:;"

def _sym_key(ch):
    """→ (wid, cat, val, dis) または None。wid: 0=半角 1=全角"""
    cp = ord(ch)
    if ch in JP_PUNCT:
        cat, val = JP_PUNCT[ch]
        wid = 0 if ch in HALF_PUNCT else 1
        dis = 1 if ch in ("ﾞ", "ﾟ") else 0    # 半角濁点は全角と WID だけでなく DIS も分けておく
        if ch in ("ﾞ", "ﾟ"): wid = 0
        return (wid, cat, val, dis)
    wid = 0
    if 0xFF01 <= cp <= 0xFF5E: wid, cp = 1, cp - 0xFEE0
    elif cp == 0x3000: return (1, 0, 0, 0)
    if cp > 0x7E: return None
    c = chr(cp)
    if c.isdigit(): return (wid, 1, cp - 48, 0)
    if "A" <= c <= "Z": return (wid, 2, cp - 65, 0)
    if "a" <= c <= "z": return (wid, 3, cp - 97, 0)
    if c == " ": return (wid, 0, 0, 0) if wid == 0 else (1, 0, 1, 0)
    if c in ASCII_PUNCT: return (wid, 4, 16 + ASCII_PUNCT.index(c), 0)
    if c in ASCII_PUNCT_OPEN: return (wid, 5, 16 + ASCII_PUNCT_OPEN.index(c), 0)
    if c in ASCII_PUNCT_CLOSE: return (wid, 6, 16 + ASCII_PUNCT_CLOSE.index(c), 0)
    return (wid, 7, 32 + cp, 0)          # 残りのASCII記号・制御文字: VAL=32+コード（≤ 8bit）

# ---------------------------------------------------------------- 漢字（生成済み表を読む）
HERE = os.path.dirname(os.path.abspath(__file__))
_KANJI = None
def kanji_table():
    global _KANJI
    if _KANJI is None:
        p = os.path.join(HERE, "..", "data", "onkei_kanji.json")
        _KANJI = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _KANJI

def reading_P(kata):
    """カタカナの読み → 先頭モーラの P（子音・拗音・母音）"""
    if not kata: return 0
    k = _kana_key(kata[0])
    if not k: return 0
    _, _, c, _, v, _ = k
    if len(kata) > 1 and kata[1] in "ャュョ":
        return P(c, 1, {"ャ": 1, "ュ": 3, "ョ": 5}[kata[1]])
    return P(c, 0, v)

# ---------------------------------------------------------------- エンコード / デコード
_DEC = None
def encode(ch):
    t = kanji_table()
    if ch in t: return t[ch]
    k = _kana_key(ch)
    if k:
        scr, sml, c, pal, v, d = k
        return (scr << 27) | (sml << 26) | (d << 24) | P(c, pal, v)
    s = _sym_key(ch)
    if s:
        wid, cat, val, d = s
        return (1 << 29) | (wid << 28) | (cat << 25) | (val << 17) | (d << 8)
    return (2 << 29) | ord(ch)          # 退避クラス

def _build_dec():
    global _DEC
    _DEC = {}
    cands = [chr(c) for c in list(range(0x00, 0x80)) + list(range(0x3000, 0x3100)) + list(range(0xFF01, 0xFFA0)) + [0x2026, 0x2025]]
    for ch in cands:
        code = encode(ch)
        if code >> 29 != 2: _DEC.setdefault(code, ch)
    for ch, code in kanji_table().items(): _DEC[code] = ch

def decode(code):
    if _DEC is None: _build_dec()
    if code >> 29 == 2 and not code >> 31: return chr(code & 0x1FFFFF)
    return _DEC[code]

# ---------------------------------------------------------------- フィールド分解と距離
def fields(code):
    p = code & 0x1FF
    f = {"cons": p >> 4, "pal": (p >> 3) & 1, "vow": p & 7}
    if code >> 31:
        f.update(kind="漢字", rad=(code >> 23) & 0xFF, lay=(code >> 21) & 3, pa=(code >> 17) & 15, pb=(code >> 13) & 15, dis=(code >> 9) & 15)
    elif code >> 29 == 0:
        f.update(kind="かな", scr=(code >> 27) & 3, small=(code >> 26) & 1, dis=(code >> 24) & 3)
    elif code >> 29 == 1:
        f = {"kind": "記号", "wid": (code >> 28) & 1, "cat": (code >> 25) & 7, "val": (code >> 17) & 255, "dis": (code >> 8) & 3}
    else:
        f = {"kind": "退避", "cp": code & 0x1FFFFF}
    return f

def phon_dist(a, b):
    """音の距離: 子音の調音特徴（位置・方法・有声）+ 母音特徴（高さ・前後・円唇）+ 拗音"""
    ca, cb, va, vb = CONS.get(a["cons"], CONS[0]), CONS.get(b["cons"], CONS[0]), VOW[a["vow"]], VOW[b["vow"]]
    d = (ca[1] != cb[1]) * 1.0 + (ca[2] != cb[2]) * 1.0 + (ca[3] != cb[3]) * 0.5
    d += abs(va[1] - vb[1]) * 0.5 + (va[2] != vb[2]) * 0.5 + (va[3] != vb[3]) * 0.5 + (a["pal"] != b["pal"]) * 0.5
    return d

def dist(c1, c2):
    """設計上の距離（小さいほど似ている）。0 = 同じ文字。"""
    if c1 == c2: return 0.0
    a, b = fields(c1), fields(c2)
    if a["kind"] != b["kind"]:
        return 4.0 + (phon_dist(a, b) if "cons" in a and "cons" in b else 4.0)   # かな⇔漢字でも読みが近ければ近い
    if a["kind"] == "かな":
        return 0.1 + phon_dist(a, b) + (a["scr"] != b["scr"]) * 0.3 + (a["small"] != b["small"]) * 0.3 + (a["dis"] != b["dis"]) * 0.2
    if a["kind"] == "漢字":
        shape = (a["rad"] != b["rad"]) * 2.0 + (a["lay"] != b["lay"]) * 1.0 + min(abs(a["pa"] - b["pa"]), 4) * 0.4 + min(abs(a["pb"] - b["pb"]), 4) * 0.4
        return 0.1 + shape + phon_dist(a, b) * 0.5
    if a["kind"] == "記号":
        return 0.1 + (a["wid"] != b["wid"]) * 0.3 + (a["cat"] != b["cat"]) * 2.0 + (a["val"] != b["val"]) * 1.0
    return 8.0

def explain(ch):
    c = encode(ch); f = fields(c)
    if "cons" in f:
        cs, vs = CONS.get(f["cons"], ("?",))[0], VOW[f["vow"]][0]
        f["音"] = cs + ("ʲ" if f["pal"] else "") + vs
    return "%s U+%04X → 0x%08X %s" % (ch, ord(ch), c, f)
