/* onkei2.c -- ONKEI-32 v2 encode/decode（表引き・二分探索）とテスト。C99、依存なし。
 * build: cc -O2 -Wall -o onkei2_test onkei2.c && ./onkei2_test ../data/onkei2_vectors.tsv */
#include <stdio.h>
#include "onkei21_tables.h"

uint32_t onkei2_encode(uint32_t cp) {
    int lo = 0, hi = ONKEI2_N - 1;
    while (lo <= hi) {
        int m = (lo + hi) / 2;
        if (onkei2_cp[m] == cp) return onkei2_code[m];
        if (onkei2_cp[m] < cp) lo = m + 1; else hi = m - 1;
    }
    return (2u << 22) | (cp & 0x1FFFFF);            /* 退避クラス */
}
uint32_t onkei2_decode(uint32_t code) {
    if ((code >> 24) == 0 && ((code >> 22) & 3) == 2) return code & 0x1FFFFF;
    int lo = 0, hi = ONKEI2_N - 1;
    while (lo <= hi) {
        int m = (lo + hi) / 2; uint32_t c = onkei2_code[onkei2_by_code[m]];
        if (c == code) return onkei2_cp[onkei2_by_code[m]];
        if (c < code) lo = m + 1; else hi = m - 1;
    }
    return 0xFFFD;
}
int main(int argc, char **argv) {
    FILE *f = fopen(argc > 1 ? argv[1] : "../data/onkei2_vectors.tsv", "r");
    if (!f) { perror("vectors"); return 2; }
    unsigned cp, code; long n = 0, bad = 0;
    while (fscanf(f, "%x %x", &cp, &code) == 2) {
        n++;
        if (onkei2_encode(cp) != code || onkei2_decode(code) != cp) { if (bad < 5) printf("NG U+%04X %08X\n", cp, code); bad++; }
    }
    printf("C v2.1: %ld vectors, %ld mismatches, table %d entries (%zu bytes)\n", n, bad, ONKEI2_N,
           sizeof onkei2_cp + sizeof onkei2_code + sizeof onkei2_by_code);
    return bad != 0;
}
