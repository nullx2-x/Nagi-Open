/*
 * tsumugi.c -- TSUMUGI integer-only inference core (C99, no deps).
 * STATUS: 骨格。乱数重みでのベンチ用。tsumugi_ref.py と同じ数式だが、まだビット一致テストはしていない。
 *         507SH(ARMv8 Cortex-A53)/ESP32-S3 では未ビルド・未検証。
 * build : cc -O2 -o tsumugi tsumugi.c && ./tsumugi 512 1536 12   (d d_ff layers)
 * TODO  : 三値をビットプレーン/LUTカーネル化(NEON, ESP32-S3 PIE), 4コア並列, 重みファイル読込, 2段ソフトマックス
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

typedef struct { int n_in, n_out; int8_t *w; uint8_t *shift; } TLin;   /* w ∈ {-1,0,+1} */
typedef struct { TLin u, g, o, up, dn; uint8_t *band; int16_t *h; } Block;

static uint32_t rs = 12345;
static uint32_t rnd(void) { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return rs; }
static inline int8_t c8(int32_t v) { return v < -127 ? -127 : v > 127 ? 127 : (int8_t)v; }

static void tlin_init(TLin *l, int n_in, int n_out) {
    l->n_in = n_in; l->n_out = n_out;
    l->w = malloc((size_t)n_in * n_out); l->shift = malloc(n_out);
    for (size_t i = 0; i < (size_t)n_in * n_out; i++) { uint32_t r = rnd() % 10; l->w[i] = r < 2 ? 1 : r < 4 ? -1 : 0; }
    int s = 0; while ((1 << (2 * s)) < n_in * 4 / 10) s++;      /* ≈ log2(sqrt(fan_in)) */
    memset(l->shift, s, n_out);
}
static void tlin(const TLin *l, const int8_t *x, int8_t *y) {
    for (int r = 0; r < l->n_out; r++) {
        const int8_t *w = l->w + (size_t)r * l->n_in; int32_t acc = 0;
        for (int j = 0; j < l->n_in; j++) acc += w[j] * x[j];      /* 三値なので実質 加減算 */
        y[r] = c8(acc >> l->shift[r]);
    }
}
static void shift_norm(int8_t *x, int n) {
    int32_t m = 0; for (int i = 0; i < n; i++) m += x[i] < 0 ? -x[i] : x[i];
    m /= n; if (!m) return;
    int s = 0;                                   /* 平均絶対値を約32へ（2のべき乗） */
    if (m < 32) { while ((m << (s + 1)) <= 45) s++; } else { while ((m >> -s) > 45) s--; }
    for (int i = 0; i < n; i++) x[i] = s >= 0 ? c8(x[i] << s) : c8(x[i] >> -s);
}
static const uint8_t BANDS[4] = {1, 3, 6, 9};

static void block_step(Block *b, int8_t *x, int d, int dff, int8_t *t1, int8_t *t2, int8_t *t3) {
    memcpy(t3, x, d); shift_norm(t3, d);
    tlin(&b->u, t3, t1); tlin(&b->g, t3, t2);
    for (int i = 0; i < d; i++) {
        int32_t a = t2[i], g = a < -64 ? 0 : a > 64 ? 128 : a + 64;
        int32_t v = (g * t1[i]) >> 7;
        b->h[i] += (int16_t)((v * 64 - b->h[i]) >> b->band[i]);
        t3[i] = c8(b->h[i] >> 6);
    }
    tlin(&b->o, t3, t1);
    for (int i = 0; i < d; i++) x[i] = c8(x[i] + t1[i]);
    memcpy(t3, x, d); shift_norm(t3, d);
    int8_t *m = malloc(dff); tlin(&b->up, t3, m);
    for (int i = 0; i < dff; i++) m[i] = m[i] > 0 ? c8((m[i] * m[i]) >> 7) : 0;
    tlin(&b->dn, m, t1); free(m);
    for (int i = 0; i < d; i++) x[i] = c8(x[i] + t1[i]);
}

int main(int argc, char **argv) {
    int d = argc > 1 ? atoi(argv[1]) : 512, dff = argc > 2 ? atoi(argv[2]) : 1536, L = argc > 3 ? atoi(argv[3]) : 12;
    int steps = argc > 4 ? atoi(argv[4]) : 200;
    Block *bl = calloc(L, sizeof(Block));
    for (int l = 0; l < L; l++) {
        tlin_init(&bl[l].u, d, d); tlin_init(&bl[l].g, d, d); tlin_init(&bl[l].o, d, d);
        tlin_init(&bl[l].up, d, dff); tlin_init(&bl[l].dn, dff, d);
        bl[l].band = malloc(d); bl[l].h = calloc(d, 2);
        for (int i = 0; i < d; i++) bl[l].band[i] = BANDS[i * 4 / d];
    }
    long params = (long)L * (3L * d * d + 2L * d * dff);
    int8_t *x = malloc(d), *t1 = malloc(d > dff ? d : dff), *t2 = malloc(d), *t3 = malloc(d);
    clock_t t0 = clock();
    for (int s = 0; s < steps; s++) {
        for (int i = 0; i < d; i++) x[i] = (int8_t)(rnd() % 61 - 30);
        for (int l = 0; l < L; l++) block_step(&bl[l], x, d, dff, t1, t2, t3);
    }
    double sec = (double)(clock() - t0) / CLOCKS_PER_SEC;
    printf("d=%d d_ff=%d L=%d core_params=%.2fM packed=%.2fMB state=%dB  %.1f steps/s (1 thread, this machine)\n",
           d, dff, L, params / 1e6, params * 1.6 / 8 / 1e6, L * d * 2, steps / sec);
    return 0;
}
