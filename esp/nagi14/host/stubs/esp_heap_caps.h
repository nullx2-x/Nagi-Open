#pragma once
#define MALLOC_CAP_INTERNAL 0
static inline unsigned heap_caps_get_free_size(int c){(void)c;return 0;}
static inline unsigned heap_caps_get_largest_free_block(int c){(void)c;return 0;}
