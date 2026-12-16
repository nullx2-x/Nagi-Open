# -*- coding: utf-8 -*-
"""
ONKEI-32 v2.1 参照実装（v2 と同じビット配置、読みの選び方だけ変更。gen_tables21.py 参照）。元は v2 の -- Python 標準ライブラリのみ。v1 (onkei.py) はそのまま残す。
STATUS: 実装済み・箱で検証（tests/test_charcode_v2.py）。507SH/ESP32 実機は未検証。

v1 からの変更:
  - 最上位8bitを「部首」にし、0 を非漢字に割り当てた → クラス用フラグ1bitを節約
  - 部品欄 COMP 8bit を追加（KanjiVG の音符 kvg:phon、なければ部首以外の上位部品）。使用頻度上位200部品は固有ID 1..200、残りはCRC32で201..255
    → 持・待・特・時（寺）のように、部首が違っても同じ部品なら近くなる
  - 読みは「最も使われる読み」（JmdictFurigana の語数、音読みを1.2倍優遇）。木=き、森=もり、日=にち
  - 読みの第2モーラを M2 2bit で追加（なし/ン/長音ウ・イ/その他）
  - 画数欄 PA/PB（15画で頭打ち）は廃止。形の情報は部首・部品・配置で持つ（理由は docs/char_code_v2.md）
ビット配置:
  漢字 : RAD 8 (1..214) | COMP 8 | LAY 2 | M2 2 | DIS 3 | P 9
  かな : 0x00 | CLS 2=00 | SCR 2 | SML 1 | DIS 2 | 予約 8 | P 9
  記号 : 0x00 | CLS 2=01 | WID 1 | CAT 3 | VAL 8 | DIS 2 | 予約 8
  退避 : 0x00 | CLS 2=10 | 0 | CP 21
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import onkei as v1
from onkei import CONS, VOW, P, reading_P, phon_dist

_KANJI = None
def kanji_table():
    global _KANJI
    if _KANJI is None:
        p = os.path.join(HERE, "..", "data", "onkei21_kanji.json")
        _KANJI = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _KANJI

def encode(ch):
    t = kanji_table()
    if ch in t: return t[ch]
    k = v1._kana_key(ch)
    if k:
        scr, sml, c, pal, v, d = k
        return (0 << 22) | (scr << 20) | (sml << 19) | (d << 17) | P(c, pal, v)
    s = v1._sym_key(ch)
    if s:
        wid, cat, val, d = s
        return (1 << 22) | (wid << 21) | (cat << 18) | (val << 10) | (d << 8)
    return (2 << 22) | ord(ch)

_DEC = None
def _build_dec():
    global _DEC
    _DEC = {}
    for c in list(range(0x00, 0x80)) + list(range(0x3000, 0x3100)) + list(range(0xFF01, 0xFFA0)) + [0x2026, 0x2025]:
        code = encode(chr(c))
        if not (code >> 24 == 0 and (code >> 22) & 3 == 2): _DEC.setdefault(code, chr(c))
    for ch, code in kanji_table().items(): _DEC[code] = ch

def decode(code):
    if _DEC is None: _build_dec()
    if code >> 24 == 0 and (code >> 22) & 3 == 2: return chr(code & 0x1FFFFF)
    return _DEC[code]

def fields(code):
    p = code & 0x1FF
    base = {"cons": p >> 4, "pal": (p >> 3) & 1, "vow": p & 7}
    rad = code >> 24
    if rad:
        return dict(base, kind="漢字", rad=rad, comp=(code >> 16) & 0xFF, lay=(code >> 14) & 3, m2=(code >> 12) & 3, dis=(code >> 9) & 7)
    cls = (code >> 22) & 3
    if cls == 0:
        return dict(base, kind="かな", scr=(code >> 20) & 3, small=(code >> 19) & 1, dis=(code >> 17) & 3, m2=0)
    if cls == 1:
        return {"kind": "記号", "wid": (code >> 21) & 1, "cat": (code >> 18) & 7, "val": (code >> 10) & 255, "dis": (code >> 8) & 3}
    return {"kind": "退避", "cp": code & 0x1FFFFF}

def dist(c1, c2):
    """v2 の設計距離（0=同一）。漢字は 部首・部品・配置・読み(先頭モーラ＋第2モーラ) で測る。"""
    if c1 == c2: return 0.0
    a, b = fields(c1), fields(c2)
    if a["kind"] != b["kind"]:
        return 4.0 + (phon_dist(a, b) if "cons" in a and "cons" in b else 4.0)
    if a["kind"] == "かな":
        return 0.1 + phon_dist(a, b) + (a["scr"] != b["scr"]) * 0.3 + (a["small"] != b["small"]) * 0.3 + (a["dis"] != b["dis"]) * 0.2
    if a["kind"] == "漢字":
        same_comp = a["comp"] == b["comp"] and 0 < a["comp"] <= 200          # ハッシュ帯(201..255)の一致は偶然の可能性があるので半分だけ
        hashed = a["comp"] == b["comp"] and a["comp"] > 200
        shape = (a["rad"] != b["rad"]) * 1.5 + (0.0 if same_comp else 0.75 if hashed else 2.0) + (a["lay"] != b["lay"]) * 0.5
        return 0.1 + shape + phon_dist(a, b) * 0.5 + (a["m2"] != b["m2"]) * 0.25
    if a["kind"] == "記号":
        return 0.1 + (a["wid"] != b["wid"]) * 0.3 + (a["cat"] != b["cat"]) * 2.0 + (a["val"] != b["val"]) * 1.0
    return 8.0

M2_NAME = {0: "", 1: "ン", 2: "ー(ウ/イ)", 3: "＋他"}
def explain(ch):
    c = encode(ch); f = fields(c)
    if "cons" in f:
        f["音"] = CONS.get(f["cons"], ("?",))[0] + ("ʲ" if f["pal"] else "") + VOW[f["vow"]][0] + M2_NAME.get(f.get("m2", 0), "")
    return "%s → 0x%08X %s" % (ch, c, f)
