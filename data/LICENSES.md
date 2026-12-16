# 研究時のデータ出典とライセンス記録

以下は開発時の記録です。辞書派生物、学習データ、モデルはいずれも配布していません。記載のライセンスは各データに関するものです。


- kanjidic2.xml.gz: (C) James William Breen & The Electronic Dictionary Research and Development Group. CC BY-SA 4.0. https://www.edrdg.org/edrdg/licence.html
- SKIP codes (inside KANJIDIC2): CC BY-SA 4.0 since 2014-12-12 (confirmed at http://www.kanji.org/dictionaries/skip_permission.htm). Required attribution:
  "The SKIP (System of Kanji Indexing by Patterns) system for ordering kanji was developed by Jack Halpern (Kanji Dictionary Publishing Society at http://www.kanji.org/), and is used with his permission."
- kanjivg.xml.gz (release r20260714): (C) Ulrich Apel, CC BY-SA 3.0. https://kanjivg.tagaini.net/
- JmdictFurigana.txt (release 2.3.1+2026-11-25): Doublevil/JmdictFurigana, "same licence as JMdict" (CC BY-SA). https://github.com/Doublevil/JmdictFurigana
- Derived files (onkei_kanji*.json, onkei2_kanji*.json, onkei2_src.json, onkei*_vectors.tsv, ../charcode/onkei*_tables*.h): derivatives of the above, so they are CC BY-SA. Mixing 3.0 and 4.0 sources: plan to release under CC BY-SA 4.0. Check this again before any external distribution.

## 2026-12-16 追加
- aozora/*.txt, aozora_corpus.txt, aozora_corpus2.txt（作品一覧 aozora/works2.tsv）: 青空文庫 (https://www.aozora.gr.jp/) の作品のうち、作品著作権フラグと人物著作権フラグがどちらも「なし」のもの（パブリックドメイン）だけを使用。取り扱い規準 https://www.aozora.gr.jp/guide/kijyunn.html 。学習用にルビ・注記・底本情報を除去しているので、再配布する場合は底本情報を残すこと（青空文庫側の希望）。aozora/list.zip（書架情報CSV）は CC BY 4.0。
- onkei21_*.json, onkei21_vectors.tsv, ../charcode/onkei21_tables*.h: v2 と同じく上記辞書データの派生物で、CC BY-SA として扱う。
- tatoeba/jpn_sentences.tsv.bz2（2026-12-16 取得）: Tatoeba (https://tatoeba.org/) の日本語文の週次エクスポート。ダウンロードページの記載どおり **CC BY 2.0 FR**（一部は CC0 1.0。日本語・英語の多くは Tanaka Corpus 由来でパブリックドメイン）。表示: "Sentences from Tatoeba (https://tatoeba.org), CC BY 2.0 FR"。ラウンド5で現代語の学習に使用（runs/r9/data_modern.npz）
- nagi/nagi_dialogues.txt: experiments/gen_nagi_r5.py が手書きテンプレートと差し込み語からルールで作った対話（外部の文章・外部の LLM は不使用）。このプロジェクトの自作データ

- data/nagi6/, data/nagi7/, data/nagi8/: このプロジェクトのルール生成データ（gen_nagi_r6.py / r7 / r8）。外部の LLM は不使用。不明の意図の入力だけ Tatoeba（CC BY 2.0 FR）の文を使用。data/nagi7/heldout_new.json は手書きの評価専用セット。
