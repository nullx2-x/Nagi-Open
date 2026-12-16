#include <string.h>
#include <math.h>
#include "lm12.h"
#include <stdlib.h>
#include "model12.h"
/* ラウンド13: 返事頭・意図頭の重み（約 58 KiB）を起動時に内部 RAM へ写す（毎回フラッシュのキャッシュから読む待ちを減らす）。
   計算の中身は同じ（同じ int8 値・同じ float の順序）。lm12_init() を呼ばなければフラッシュ上の表をそのまま使う */
static const int8_t *pR = M12_R, *pI = M12_I; static const float *psR = M12_sR, *pbR = M12_bR;
int lm12_init(void){
    int8_t *r = malloc(sizeof M12_R); float *s = malloc(sizeof M12_sR), *b = malloc(sizeof M12_bR); int8_t *i = malloc(sizeof M12_I);
    if (!r || !s || !b || !i){ free(r); free(s); free(b); free(i); return 0; }
    memcpy(r, M12_R, sizeof M12_R); memcpy(s, M12_sR, sizeof M12_sR); memcpy(b, M12_bR, sizeof M12_bR); memcpy(i, M12_I, sizeof M12_I);
    pR = r; psR = s; pbR = b; pI = i; return (int)(sizeof M12_R + sizeof M12_sR + sizeof M12_bR + sizeof M12_I);
}
int lm12_nrep(void){ return M12_NREP; }
int lm12_nint(void){ return M12_NINT; }
const char *lm12_rep_text(int k){ return M12_REP[k]; }
const char *lm12_intent_name(int k){ return M12_INT[k]; }
int lm12_is_fallback(int r){ for (int i = 0; i < M12_NFB; i++) if (M12_FB[i] == r) return 1; return 0; }
static uint32_t crc_tab[256]; static int crc_ok;
static uint32_t crc32b(const unsigned char *p, int n){
    if (!crc_ok){ for (uint32_t i = 0; i < 256; i++){ uint32_t c = i; for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1; crc_tab[i] = c; } crc_ok = 1; }
    uint32_t c = 0xFFFFFFFFu; for (int i = 0; i < n; i++) c = crc_tab[(c ^ p[i]) & 0xFF] ^ (c >> 8); return c ^ 0xFFFFFFFFu;
}
static int u8enc(uint32_t cp, unsigned char *o){
    if (cp < 0x80){ o[0] = cp; return 1; }
    if (cp < 0x800){ o[0] = 0xC0 | (cp >> 6); o[1] = 0x80 | (cp & 0x3F); return 2; }
    if (cp < 0x10000){ o[0] = 0xE0 | (cp >> 12); o[1] = 0x80 | ((cp >> 6) & 0x3F); o[2] = 0x80 | (cp & 0x3F); return 3; }
    o[0] = 0xF0 | (cp >> 18); o[1] = 0x80 | ((cp >> 12) & 0x3F); o[2] = 0x80 | ((cp >> 6) & 0x3F); o[3] = 0x80 | (cp & 0x3F); return 4;
}
#define MAXCP 200
int lm12_forward(const char *prompt, float *rl, float *il){
    uint32_t cp[MAXCP + 2]; int n = 0; cp[n++] = '^';
    const unsigned char *s = (const unsigned char *)prompt;
    while (*s && n < MAXCP + 1){
        uint32_t c = *s++; int extra = 0;
        if (c >= 0xF0){ c &= 0x07; extra = 3; } else if (c >= 0xE0){ c &= 0x0F; extra = 2; } else if (c >= 0xC0){ c &= 0x1F; extra = 1; }
        while (extra-- && (*s & 0xC0) == 0x80) c = (c << 6) | (*s++ & 0x3F);
        cp[n++] = c;
    }
    cp[n++] = '$';
    float h[M12_DIM]; for (int d = 0; d < M12_DIM; d++) h[d] = 0;
    int nf = 0; unsigned char buf[1 + 3 * 4];
    for (int g = 1; g <= 3; g++) for (int i = 0; i + g <= n; i++){
        int L = 0; buf[L++] = 'g'; for (int j = 0; j < g; j++) L += u8enc(cp[i + j], buf + L);
        int b = crc32b(buf, L) % M12_BUCKETS; const int8_t *e = M12_E + b * M12_DIM; float sc = M12_sE[b];
        for (int d = 0; d < M12_DIM; d++) h[d] += sc * e[d];
        nf++;
    }
    for (int d = 0; d < M12_DIM; d++) h[d] /= (float)nf;
    for (int k = 0; k < M12_NREP; k++){ const int8_t *w = pR + k * M12_DIM; float a = 0; for (int d = 0; d < M12_DIM; d++) a += w[d] * h[d]; rl[k] = a * psR[k] + pbR[k]; }
    for (int k = 0; k < M12_NINT; k++){ const int8_t *w = pI + k * M12_DIM; float a = 0; for (int d = 0; d < M12_DIM; d++) a += w[d] * h[d]; il[k] = a * M12_sI[k] + M12_bI[k]; }
    return nf;
}
int lm12_argmax(const float *x, int n){ int b = 0; for (int i = 1; i < n; i++) if (x[i] > x[b]) b = i; return b; }
void lm12_topk(const float *x, int n, int k, int *idx){
    for (int j = 0; j < k; j++) idx[j] = -1;
    for (int i = 0; i < n; i++){
        int p = k; while (p > 0 && (idx[p - 1] < 0 || x[i] > x[idx[p - 1]])) p--;
        if (p >= k) continue;
        for (int j = k - 1; j > p; j--) idx[j] = idx[j - 1];
        idx[p] = i;
    }
}
static uint32_t xs(uint32_t *s){ uint32_t x = *s ? *s : 1; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return *s = x; }
int lm12_sample(const float *rl, float temp, int topk, uint32_t *rng){
    if (temp <= 0 || topk <= 1) return lm12_argmax(rl, M12_NREP);
    if (topk > 64) { topk = 64; }
    int idx[64]; float p[64], z = 0; lm12_topk(rl, M12_NREP, topk, idx);
    for (int j = 0; j < topk; j++){ p[j] = expf((rl[idx[j]] - rl[idx[0]]) / temp); z += p[j]; }
    float u = (xs(rng) >> 8) * (1.0f / 16777216.0f) * z;
    for (int j = 0; j < topk; j++){ u -= p[j]; if (u <= 0) return idx[j]; }
    return idx[topk - 1];
}
static void rep_all(char *s, const char *a, const char *b){   /* s 内の a を b に（b は a 以下の長さ） */
    size_t la = strlen(a), lb = strlen(b); char *r = s, *w = s;
    while (*r){ if (!strncmp(r, a, la)){ memcpy(w, b, lb); w += lb; r += la; } else *w++ = *r++; }
    *w = 0;
}
void lm12_tone(const char *r, int n, int gap, int first, char *out, int outsz){
    const char *pre = (first && gap == 2) ? "\xe4\xb9\x85\xe3\x81\x97\xe3\x81\xb6\xe3\x82\x8a\xef\xbc\x81" : (first && gap == 1) ? "\xe3\x81\x8a\xe3\x81\x8b\xe3\x81\x88\xe3\x82\x8a\xef\xbc\x81" : "";
    out[0] = 0; strncat(out, pre, outsz - 1); strncat(out, r, outsz - 1 - strlen(out));
    if (n < 3){ rep_all(out, "\xef\xbc\x81", "\xe3\x80\x82"); rep_all(out, "\xe3\x80\x9c", ""); }
    else if (n >= 8) strncat(out, "\xe3\x81\x82\xe3\x81\xaa\xe3\x81\x9f\xe3\x81\xa8\xe8\xa9\xb1\xe3\x81\x99\xe3\x81\xae\xe3\x80\x81\xe6\xa5\xbd\xe3\x81\x97\xe3\x81\x84\xe3\x81\xaa\xef\xbc\x81", outsz - 1 - strlen(out));
}
/* ラウンド13: 情報のない入力（記号を除くと文字が0種、または同じ1文字の2回以上の繰り返し: 「ああああ」「ww」「？？？」）なら 1 */
static int is_punct(uint32_t c){
    static const uint32_t P[] = {0x3001,0x3002,0xFF01,0xFF1F,0x21,0x3F,0x301C,0x30FC,0x2026,0x30FB,0x2C,0x2E,0x20,0x3000,0x09,0x300C,0x300D,0xFF5E,0x7E,0x301C};
    for (unsigned i = 0; i < sizeof P / sizeof P[0]; i++){ if (P[i] == c) return 1; }
    return 0;
}
int lm12_low_info(const char *prompt){
    const unsigned char *s = (const unsigned char *)prompt; uint32_t first = 0; int cnt = 0;
    while (*s){
        uint32_t c = *s++; int extra = 0;
        if (c >= 0xF0){ c &= 0x07; extra = 3; } else if (c >= 0xE0){ c &= 0x0F; extra = 2; } else if (c >= 0xC0){ c &= 0x1F; extra = 1; }
        while (extra-- && (*s & 0xC0) == 0x80) c = (c << 6) | (*s++ & 0x3F);
        if (is_punct(c)) continue;
        if (cnt == 0) first = c; else if (c != first) return 0;
        cnt++;
    }
    return cnt == 0 || cnt >= 2;
}
/* 聞き返しの返事だけから選ぶ（低情報入力のとき）。他の返事のロジットを捨て、同じ温度・上位 k で */
int lm12_sample_fallback(const float *rl, float temp, uint32_t *rng){
    static float tmp[M12_NREP];
    for (int k = 0; k < M12_NREP; k++) tmp[k] = -1e30f;
    for (int i = 0; i < M12_NFB; i++) tmp[M12_FB[i]] = rl[M12_FB[i]];
    return lm12_sample(tmp, temp, M12_NFB, rng);
}
