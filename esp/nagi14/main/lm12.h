/* ラウンド13（R13 C64s0）: 発話全体→意図14種（ability 追加）＋返事858種から選ぶ。int8 行ごと尺度、float 計算。API は lm12 のまま */
#ifndef LM12_H
#define LM12_H
#include <stdint.h>
int lm12_nrep(void);
int lm12_nint(void);
const char *lm12_rep_text(int k);
const char *lm12_intent_name(int k);
int lm12_is_fallback(int rep);
/* プロンプト(UTF-8) → 返事ロジット(822) と意図ロジット(13)。戻り値: 使った特徴の数 */
int lm12_forward(const char *prompt, float *rep_logits, float *int_logits);
int lm12_argmax(const float *x, int n);
/* 上位 k 個を降順で idx に書く（同点は小さい番号が先） */
void lm12_topk(const float *x, int n, int k, int *idx);
/* 温度＋上位 k で返事番号を1つ選ぶ。temp<=0 なら最大 */
int lm12_sample(const float *rep_logits, float temp, int topk, uint32_t *rng);
/* gen_5ax_r10.py の tone(): 選んだ返事に時間・親密度の規則を掛ける。n=親密度, gap=0/1/2, first=セッション最初 */
void lm12_tone(const char *r, int n, int gap, int first, char *out, int outsz);
/* 起動時に頭の重みを RAM へ写す。戻り値: 写したバイト数（0 = 失敗、フラッシュのまま動く） */
int lm12_init(void);
/* 情報のない入力（記号を除いて0文字、または同じ1文字の2回以上の繰り返し）なら 1 */
int lm12_low_info(const char *prompt);
/* 聞き返しの返事（M12_FB）だけから選ぶ */
int lm12_sample_fallback(const float *rep_logits, float temp, uint32_t *rng);
#endif
