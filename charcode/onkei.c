/* onkei.c -- ONKEI-32 encode/decode（表引き・二分探索）とテスト。C99、依存なし。
 * build: cc -O2 -o onkei_test onkei.c && ./onkei_test ../data/onkei_vectors.tsv
 */
#include <stdio.h>
#include <stdlib.h>
#include "onkei_tables.h"

uint32_t onkei_encode(uint32_t cp) {
    int lo = 0, hi = ONKEI_N - 1;
    while (lo <= hi) { int m = (lo + hi) / 2; if (onkei_cp[m] == cp) return onkei_code[m]; if (onkei_cp[m] < cp) lo = m + 1; else hi = m - 1; }
    return (2u << 29) | (cp & 0x1FFFFF);                       /* 退避クラス */
}
uint32_t onkei_decode(uint32_t code) {
    if ((code >> 29) == 2) return code & 0x1FFFFF;
    int lo = 0, hi = ONKEI_N - 1;
    while (lo <= hi) { int m = (lo + hi) / 2; uint32_t c = onkei_code[onkei_by_code[m]];
        if (c == code) return onkei_cp[onkei_by_code[m]];
        if (c < code) lo = m + 1; else hi = m - 1;
    }
    return 0xFFFD;
}
int main(int argc, char **argv) {
    FILE *f = fopen(argc > 1 ? argv[1] : "../data/onkei_vectors.tsv", "r");
    if (!f) { perror("vectors"); return 2; }
    unsigned cp, code; long n = 0, bad = 0;
    while (fscanf(f, "%x %x", &cp, &code) == 2) {
        n++;
        if (onkei_encode(cp) != code || onkei_decode(code) != cp) { if (bad < 5) printf("NG U+%04X %08X\n", cp, code); bad++; }
    }
    printf("C: %ld vectors, %ld mismatches, table %d entries (%zu bytes)\n", n, bad, ONKEI_N,
           sizeof onkei_cp + sizeof onkei_code + sizeof onkei_by_code);
    return bad != 0;
}
