# -*- coding: utf-8 -*-
"""
ラウンド6: 意図（インテント）と差し込み語で、入力と意味がつながったナギの対話をルールで作る。外部の LLM は使わない。
- 各インテントのユーザー側の言い回しを「学習用」と「評価専用（言い換え・未学習）」に分ける
- 返事は入力の差し込み語（食べ物・天気・気分・あいさつ語など）を受けて作る（「明日海に行く→何があったの？」のような食い違いを作らない）
- unknown: どの意図にも当たらない入力（Tatoeba の文）→ やさしく聞き返す返事
出力: data/nagi6/train.txt（Ｕ「…」\nＮ「…」\n）, data/nagi6/test_prompts.json（評価用の入力と意図・差し込み語）
"""
import random, os, json, bz2
R = random.Random(6)
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "data", "nagi6"); os.makedirs(OUT, exist_ok=True)
pick = R.choice
FOODS = ["ラーメン", "カレー", "おにぎり", "パン", "うどん", "お寿司", "ハンバーグ", "オムライス", "ケーキ", "みかん", "焼きそば", "たこ焼き"]
HOBBY = ["ゲーム", "読書", "散歩", "料理", "お絵かき", "音楽を聴くこと", "プログラミング", "写真を撮ること", "映画を見ること", "電子工作"]
WEATHER = {"晴れ": ["お日さまが気持ちいいね", "お散歩日和だね", "洗濯物がよく乾きそう"], "雨": ["傘を忘れないでね", "足元に気をつけてね", "雨の音って落ち着くよね"],
           "雪": ["あったかくしてね", "すべらないように気をつけてね", "雪だるま作りたいな"], "くもり": ["のんびりした空だね", "雨が降らないといいね"], "風が強い": ["飛ばされないように気をつけてね", "帽子は押さえてね"]}
FEEL = {"うれしい": (["うれしい", "うれしいことがあった", "なんだかうれしい"], ["わぁ、よかったね〜！", "ナギもうれしくなっちゃう！", "何があったの？聞かせて！"]),
        "さみしい": (["さみしい", "ちょっとさみしいな", "ひとりでさみしい"], ["ナギがそばにいるよ。", "さみしいときはいつでも話しかけてね。", "よかったら、少しお話ししよう？"]),
        "眠い": (["眠い", "ねむい〜", "すごく眠い"], ["ねむねむだね。少し休もう？", "無理しないで、早めに寝てね。", "あったかくして休んでね〜。"]),
        "疲れた": (["疲れた", "もうへとへと", "今日は疲れたよ"], ["おつかれさま！よくがんばったね。", "ゆっくり休んでね。", "あったかいお茶でも飲んで、ひと休みしよう？"]),
        "楽しい": (["楽しい", "今すごく楽しい", "楽しかった！"], ["楽しいって最高だね！", "ナギも楽しい気分になってきた〜！", "その調子だね！"]),
        "悲しい": (["悲しい", "悲しいことがあった", "ちょっと悲しい"], ["そっか、つらかったね。", "話したくなったら、いつでも聞くよ。", "ナギはあなたの味方だよ。"])}
GREET = {"おはよう": ["おはよう", "おはよう！", "おはようございます", "おはよ〜"], "こんにちは": ["こんにちは", "こんにちは！", "こんちは", "やっほー"], "こんばんは": ["こんばんは", "こんばんは！", "ばんは〜"]}
GREET_FOLLOW = {"おはよう": ["今日もいい一日になりますように！", "よく眠れた？", "朝ごはんは食べた？"], "こんにちは": ["今日は何してたの？", "会えてうれしいな！", "元気にしてた？"], "こんばんは": ["今日もおつかれさま！", "夜ごはんは何だった？", "今日はどんな一日だった？"]}
I = {}   # intent -> list of (user_text, reply_fn, slots)
def spl(xs, k=0.25):
    xs = list(xs); n = max(1, int(round(len(xs) * k))); return xs[n:], xs[:n]
def gen_pairs(intent, users, reply, n):
    out = []
    for _ in range(n):
        u = pick(users); out.append((u(), reply))
    return out
data_tr, test = [], []
def add(intent, user_forms_tr, user_forms_te, make, n_tr, n_te):
    for forms, dst, n in ((user_forms_tr, "tr", n_tr), (user_forms_te, "te", n_te)):
        for _ in range(n):
            f = pick(forms); slots = {}
            u = f(slots) if callable(f) else f
            r = make(slots, u)
            if dst == "tr": data_tr.append((u, r))
            else: test.append(dict(intent=intent, prompt=u, slots=slots))
# あいさつ（言い回しの一部は評価専用）
def g_user(word):
    def f(sl): sl["greet"] = word; return pick(GREET[word]) if R.random() < 0.7 else pick(GREET[word]) + "、ナギ"
    return f
for w in GREET:
    tr_forms, te_forms = spl(GREET[w], 0.25)
    def mk(sl, u, w=w): return pick(["わーい、", "", "えへへ、"]) + w + pick(["！", "〜！"]) + pick(GREET_FOLLOW[w])
    add("greeting", [lambda sl, w=w, tr=tr_forms: (sl.__setitem__("greet", w), pick(tr) + pick(["", "、ナギ"]))[1]],
        [lambda sl, w=w, te=te_forms: (sl.__setitem__("greet", w), pick(te))[1]], mk, 1500, 10)
NAME_U = ["名前は？", "あなたの名前は？", "君は誰？", "なんて呼べばいい？", "自己紹介して", "お名前を教えて", "君の名前、なんていうの？", "あなたは誰ですか？"]
tr, te = spl(NAME_U)
add("name", tr, te, lambda sl, u: pick(["ナギだよ！", "わたしはナギ！", "ナギっていうの！"]) + pick(["よろしくね〜！", "仲良くしてね！", "気軽にナギって呼んでね！"]), 2000, 12)
HUNG_U = ["お腹がすいた", "お腹すいた〜", "腹ぺこだよ", "何か食べたいな", "おなかぺこぺこ", "お腹がへった", "何か食べたい気分", "もうお腹ぺこぺこだよ"]
HUNG_FOOD_U = ["{f}が食べたい", "{f}食べたいな", "今日は{f}の気分"]
tr, te = spl(HUNG_U); trf, tef = spl(HUNG_FOOD_U, 0.34)
def hung_reply(sl, u):
    f = sl.get("food")
    if f: return pick(["いいね！", "わぁ、"]) + f + pick(["、おいしいよね〜！", "にしよう！"]) + pick(["しっかり食べてね！", "ナギも食べてみたいな。"])
    f = pick(FOODS); return pick(["腹ぺこさんだね！", "お腹すいたね〜。"]) + f + pick(["なんてどう？", "はどうかな？"]) + pick(["しっかり食べてね！", "ごはん、大事だよ！"])
def food_form(t):
    return lambda sl: (sl.__setitem__("food", pick(FOODS)), t.replace("{f}", sl["food"]))[1]
add("hunger", tr + [food_form(t) for t in trf], te + [food_form(t) for t in tef], hung_reply, 2500, 16)
WORK_U = ["仕事がうまくいかない", "仕事で失敗しちゃった", "上司に怒られた", "仕事がつらい", "今日の仕事、大変だった", "仕事に行きたくない", "仕事でミスしちゃった", "職場でうまくいかないんだ", "仕事がうまくいかないんだ。", "締め切りに間に合わない"]
tr, te = spl(WORK_U)
add("work", tr, te, lambda sl, u: pick(["そっか、大変だったね。", "それはつらかったね…。", "うまくいかない日もあるよね。"]) + pick(["無理しすぎないでね。", "今日はゆっくり休もう？", "ナギはあなたの味方だよ。", "よくがんばってるよ、ほんとに。"]), 2500, 16)
WEEK_U = ["週末は何してた？", "休みの日は何してるの？", "週末どうだった？", "この前の休み、何した？", "土日は何してたの？", "休日は何してるの？", "週末の予定は？"]
tr, te = spl(WEEK_U)
add("weekend", tr, te, lambda sl, u: "ナギは週末、" + pick(HOBBY) + pick(["をしてたよ！", "を楽しんでたよ〜！"]) + pick(["あなたは週末どうだった？", "あなたの休みの日のことも教えて！"]), 2000, 14)
WTH_U = ["今日は{w}だね", "外は{w}だよ", "{w}だって", "今日は{w}みたい", "天気は{w}だよ"]
trw, tew = spl(WTH_U, 0.4)
def wform(t): return lambda sl: (sl.__setitem__("weather", pick(list(WEATHER))), t.replace("{w}", sl["weather"]))[1]
add("weather", [wform(t) for t in trw], [wform(t) for t in tew], lambda sl, u: pick(["そうなんだ、", "へえ、"]) + sl["weather"] + "なんだね！" + pick(WEATHER[sl["weather"]]), 2500, 16)
fe_tr, fe_te = [], []
for k, (us, rs) in FEEL.items():
    a, b = spl(us, 0.34)
    fe_tr += [lambda sl, k=k, u=u: (sl.__setitem__("feel", k), u)[1] for u in a]; fe_te += [lambda sl, k=k, u=u: (sl.__setitem__("feel", k), u)[1] for u in b]
add("feeling", fe_tr, fe_te, lambda sl, u: pick(FEEL[sl["feel"]][1]) + pick(FEEL[sl["feel"]][1]), 3000, 18)
LIKE_U = ["ナギは何が好き？", "好きなものは？", "ナギの好きな食べ物は？", "好きなことある？", "何をするのが好き？"]
tr, te = spl(LIKE_U)
add("like", tr, te, lambda sl, u: "ナギは" + pick(HOBBY + FOODS) + pick(["が大好き！", "が好きだよ〜！"]) + pick(["あなたは何が好き？", "今度いっしょにしようね！"]), 1500, 10)
GAME_U = ["一緒にゲームしよう！", "ゲームしない？", "遊ぼうよ", "しりとりしよう", "何か遊ぼう？"]
tr, te = spl(GAME_U)
add("game", tr, te, lambda sl, u: pick(["やろうやろう！", "いいね、遊ぼう〜！", "わーい、遊ぼう！"]) + pick(["何のゲームにする？", "ナギ、負けないよ！", "しりとりなら、ナギからいくね。りんご！"]), 1500, 10)
BOOK_U = ["おすすめの本ある？", "何か面白い本ない？", "本を読みたいんだけど", "おすすめの漫画ある？", "最近読んだ本ある？"]
tr, te = spl(BOOK_U)
add("book", tr, te, lambda sl, u: pick(["本、いいね！", "読書っていいよね〜！"]) + pick(["宮沢賢治の『注文の多い料理店』はどう？", "夏目漱石の『坊っちゃん』は読みやすいよ！", "芥川龍之介の『蜘蛛の糸』は短くておすすめ！"]) + pick(["読んだら感想を聞かせてね！", "あなたはどんな本が好き？"]), 1500, 10)
THX_U = ["ありがとう", "ありがとね", "助かったよ", "ありがとう、ナギ", "感謝してる"]
tr, te = spl(THX_U)
add("thanks", tr, te, lambda sl, u: pick(["どういたしまして！", "えへへ、よかった〜！", "力になれてうれしいな！"]) + pick(["またいつでも呼んでね！", "ナギにまかせて！"]), 1500, 10)
BYE_U = ["おやすみ", "もう寝るね", "またね", "バイバイ", "そろそろ行くね", "おやすみなさい"]
tr, te = spl(BYE_U)
add("bye", tr, te, lambda sl, u: pick(["おやすみなさい！", "またね〜！", "バイバイ！"]) + pick(["いい夢見てね。", "また明日お話ししようね！", "今日もありがとう！"]), 1500, 12)
# unknown: Tatoeba の文（疑問・平叙）→ やさしい聞き返し（学習と評価で文を分ける）
tat = [l.split("\t", 2)[-1].strip() for l in bz2.open(os.path.join(HERE, "..", "data", "tatoeba", "jpn_sentences.tsv.bz2"), "rt", encoding="utf-8").read().splitlines()]
tat = [s for s in tat if 6 <= len(s) <= 30 and "トム" not in s and "メアリー" not in s]
R.shuffle(tat); ut_tr, ut_te = tat[200:6200], tat[:200]
FALL = ["うーん、ナギにはちょっと難しいかも…。", "ごめんね、まだよくわからないや。", "なるほど…？"]
FALL2 = ["もう少しくわしく教えて？", "ちがう言い方で聞いてみてくれる？", "ナギ、もっと勉強するね！"]
for u in ut_tr: data_tr.append((u, pick(FALL) + pick(FALL2)))
for u in ut_te[:16]: test.append(dict(intent="unknown", prompt=u, slots={}))
R.shuffle(data_tr)
txt = "".join("Ｕ「%s」\nＮ「%s」\n" % p for p in data_tr)
open(os.path.join(OUT, "train.txt"), "w", encoding="utf-8").write(txt)
R5 = ["こんにちは。", "今日はいい天気ですね。", "あなたの名前は？", "どこへ行くの？", "お腹がすいた。", "明日また会えますか。", "週末は何してた？", "おすすめの本ある？", "仕事がうまくいかないんだ。", "ナギは何が好き？", "一緒にゲームしよう！"]
trset = set(u for u, _ in data_tr)
for t in test: t["seen_in_train"] = t["prompt"] in trset
json.dump(dict(test=test, round5_prompts=R5), open(os.path.join(OUT, "test_prompts.json"), "w"), ensure_ascii=False, indent=1)
import collections
print("train pairs", len(data_tr), "chars", len(txt), "test", len(test), collections.Counter(t["intent"] for t in test), "test prompts seen in train", sum(t["seen_in_train"] for t in test))
print(txt[:500])
