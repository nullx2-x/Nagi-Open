/* Host policy tests only. Never linked into the firmware or dialogue CLI. */
#include "lm12.h"
#include <stdio.h>
int lm12_init(void) { return 0; }
int lm12_nrep(void) { return 1; }
int lm12_nint(void) { return 1; }
const char *lm12_rep_text(int k) { (void)k; return "test"; }
const char *lm12_intent_name(int k) { (void)k; return "greeting"; }
int lm12_is_fallback(int r) { (void)r; return 0; }
int lm12_forward(const char *s, float *r, float *i) {
    *r = *i = 0;
    return *s != 0;
}
int lm12_low_info(const char *s) { return !*s; }
int lm12_argmax(const float *x, int n) { (void)x; (void)n; return 0; }
int lm12_sample(const float *r, float t, int k, uint32_t *rng) {
    (void)r; (void)t; (void)k; (void)rng;
    return 0;
}
int lm12_sample_fallback(const float *r, float t, uint32_t *rng) {
    return lm12_sample(r, t, 1, rng);
}
void lm12_tone(const char *r, int n, int gap, int first, char *out, int size) {
    snprintf(out, size, "%s%s%s", first && gap == 1 ? "おかえり" : "",
             r, n >= 8 ? "あなたと話すの" : "");
}
