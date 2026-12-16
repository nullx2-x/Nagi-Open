# -*- coding: utf-8 -*-
"""青空文庫（著作権なしの作品のみ）から小さな学習コーパスを作る。出力: data/aozora/*.txt, data/aozora_corpus.txt"""
import csv, io, os, re, sys, time, zipfile, urllib.request, random
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"); A = os.path.join(D, "aozora"); os.makedirs(A, exist_ok=True)
UA = {"User-Agent": "tiny-ai-research/0.1 (personal, low-rate)"}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
lst = os.path.join(A, "list.zip")
if not os.path.exists(lst):
    open(lst, "wb").write(get("https://www.aozora.gr.jp/index_pages/list_person_all_extended_utf8.zip"))
z = zipfile.ZipFile(lst); name = z.namelist()[0]
rows = list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")))
print("rows", len(rows))
pd_rows = [r for r in rows if r.get("作品著作権フラグ") == "なし" and r.get("人物著作権フラグ") == "なし"
           and r.get("テキストファイルURL", "").endswith(".zip") and "新字新仮名" in r.get("文字遣い種別", "")
           and r.get("分類番号", "").startswith("NDC 9")]
seen, picks = set(), []
random.seed(1); random.shuffle(pd_rows)
per_author = {}
for r in pd_rows:
    if r["作品ID"] in seen: continue
    a = r["姓"] + r["名"]
    if per_author.get(a, 0) >= 10: continue
    per_author[a] = per_author.get(a, 0) + 1; seen.add(r["作品ID"]); picks.append(r)
print("candidates", len(picks))
def clean(t):
    t = re.sub(r"《[^》]*》", "", t); t = t.replace("｜", "")
    t = re.sub(r"［＃[^］]*］", "", t)
    parts = re.split(r"-{20,}", t)
    if len(parts) >= 3: t = parts[0].split("\n")[0] + "\n" + "".join(parts[2:])
    t = t.split("底本：")[0]
    return "\n".join(l.strip() for l in t.splitlines() if l.strip())
total = 0; meta = []
for r in picks:
    if total > 12_500_000: break
    out = os.path.join(A, r["作品ID"] + ".txt")
    try:
        if not os.path.exists(out):
            zb = zipfile.ZipFile(io.BytesIO(get(r["テキストファイルURL"].replace("http://", "https://"))))
            tx = [n for n in zb.namelist() if n.endswith(".txt")][0]
            open(out, "w", encoding="utf-8").write(clean(zb.read(tx).decode("cp932", errors="replace")))
            time.sleep(0.5)
        n = len(open(out, encoding="utf-8").read()); total += n
        meta.append("%s\t%s\t%s%s\t%d" % (r["作品ID"], r["作品名"], r["姓"], r["名"], n))
    except Exception as e:
        print("skip", r["作品ID"], e)
open(os.path.join(A, "works2.tsv"), "w", encoding="utf-8").write("作品ID\t作品名\t著者\t文字数\n" + "\n".join(meta) + "\n")
with open(os.path.join(D, "aozora_corpus2.txt"), "w", encoding="utf-8") as f:
    for m in meta: f.write(open(os.path.join(A, m.split("\t")[0] + ".txt"), encoding="utf-8").read() + "\n")
print("works", len(meta), "chars", total)
