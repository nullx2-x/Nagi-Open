# -*- coding: utf-8 -*-
"""
ONKEI v2.1 表ジェネレータ。v2 との違いは「読みの選び方」だけ（ビット配置・部品欄は v2 と同じ）:
  - 音符(kvg:phon)を共有する字が SERIES_MIN 字以上ある「音符系列」に属する字は、
    系列内で最も多い音読みを持っていればそれを、持っていなければ自分の最頻の音読みを代表の読みにする
    （形声文字の音符は音読みを担うので、系列内の近さが読みにも出る）
  - 音符を持たない字（木・森・日など）は v2 と同じ「最もよく使われる読み」（木=き のまま）
"""
import json, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import gen_tables2 as g2, onkei2_prep as prep
DATA = os.path.join(HERE, "..", "data")
SERIES_MIN = 3
MIN_SHARE = 0.2   # 系列の音読みが、その字の最頻の音読みの語数の2割以上使われているときだけ採用

def root_phon(src, ch, depth=0):
    """音符の連鎖をたどって根の音符にする（荷→何→可 のように）"""
    ph = (src.get(ch, {}).get("kvg") or {}).get("phon")
    if not ph or len(ph) != 1 or ph == ch or depth > 4: return ph if ph and len(ph) == 1 else None
    up = root_phon(src, ph, depth + 1)
    return up if up and len(up) == 1 else ph

def series_readings(src):
    mem = collections.defaultdict(list)
    for ch, s in src.items():
        ph = s.get("root_phon")
        if ph: mem[ph].append(ch)
    maj = {}
    for ph, chs in mem.items():
        if len(chs) < SERIES_MIN: continue
        c = collections.Counter(r for ch in chs for r in set(src[ch]["on"]))
        if c: maj[ph] = c.most_common(1)[0][0]
    return mem, maj

def choose(src, cnt):
    for ch, s in src.items():
        rp = root_phon(src, ch)
        s["root_phon"] = rp
        if rp and s["kvg"]: s["kvg"] = dict(s["kvg"], phon=rp)       # 部品欄も根の音符に揃える
    mem, maj = series_readings(src)
    changed = {}
    for ch, s in src.items():
        ph = s.get("root_phon")
        if not ph or ph not in maj or not s["on"]: continue
        _, sc = prep.score_readings(ch, s, cnt)
        on_sc = {r: sc.get((r, "on"), 0) for r in s["on"]}
        best_on = max(s["on"], key=lambda r: (on_sc[r], -s["on"].index(r)))
        if maj[ph] in s["on"] and on_sc[maj[ph]] >= MIN_SHARE * max(1, on_sc[best_on]): new = maj[ph]
        else: new = best_on
        if new != s["reading"]:
            changed[ch] = (s["reading"], new); s["reading"] = new; s["rkind"] = "on"
    return changed

def build(jis_only=False):
    src = json.load(open(os.path.join(DATA, "onkei2_src.json"), encoding="utf-8"))
    _, _, cnt = prep.load()
    changed = choose(src, cnt)
    json.dump(src, open(os.path.join(DATA, "onkei21_src.json"), "w", encoding="utf-8"), ensure_ascii=False)
    # gen_tables2.build は onkei2_src.json を読むので、一時的に差し替えて同じ手順で作る
    orig = g2.os.path.join
    g2.os.path.join = lambda *a: orig(*a[:-1], "onkei21_src.json") if a[-1] == "onkei2_src.json" else orig(*a)
    try: table, _, salted = g2.build(jis_only)
    finally: g2.os.path.join = orig
    return table, salted, changed

if __name__ == "__main__":
    import onkei21
    jis_only = "--jis-only" in sys.argv
    table, salted, changed = build(jis_only)
    sfx = "_jis" if jis_only else ""
    json.dump(table, open(os.path.join(DATA, "onkei21_kanji%s.json" % sfx), "w", encoding="utf-8"), ensure_ascii=False)
    g2.onkei2 = onkei21
    n, b = g2.write_c(table, os.path.join(HERE, "onkei21_tables%s.h" % sfx))
    print("v2.1 kanji=%d 読み変更=%d字 再ハッシュ=%d字 C表 entries=%d bytes=%d" % (len(table), len(changed), len(salted), n, b))
    print(" 例:", " ".join("%s:%s→%s" % (c, a, b) for c, (a, b) in list(changed.items()) if c in "持待特時詩侍河何荷歌江紅功攻空銅胴洞筒坂板版販飯清晴請精静情"))
