/* ホスト照合: 標準入力から1行1プロンプト → 「意図番号 TAB top20 TAB 返事ロジット TAB 意図ロジット TAB tone(top1) TAB 低情報 TAB 低情報時の聞き返し(greedy)」 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "lm12.h"
int main(int argc, char **argv){
    static char line[2048], out[1024]; float rl[2000], il[64]; int idx[20]; uint32_t rng = 1;
    int n = argc > 1 ? atoi(argv[1]) : 5, gap = argc > 2 ? atoi(argv[2]) : 1, first = argc > 3 ? atoi(argv[3]) : 1;
    if (getenv("LM12_INIT")) lm12_init();
    while (fgets(line, sizeof line, stdin)){
        line[strcspn(line, "\r\n")] = 0; lm12_forward(line, rl, il); lm12_topk(rl, lm12_nrep(), 20, idx);
        printf("%d\t", lm12_argmax(il, lm12_nint())); for (int j = 0; j < 20; j++) printf(j ? ",%d" : "%d", idx[j]);
        printf("\t"); for (int k = 0; k < lm12_nrep(); k++) printf(k ? ",%.6g" : "%.6g", rl[k]);
        printf("\t"); for (int k = 0; k < lm12_nint(); k++) printf(k ? ",%.6g" : "%.6g", il[k]);
        lm12_tone(lm12_rep_text(idx[0]), n, gap, first, out, sizeof out); printf("\t%s", out);
        printf("\t%d\t%d\n", lm12_low_info(line), lm12_sample_fallback(rl, 0.f, &rng));
    }
}
