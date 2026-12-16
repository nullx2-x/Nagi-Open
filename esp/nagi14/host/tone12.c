#include <stdio.h>
#include <stdlib.h>
#include "lm12.h"
int main(int argc, char **argv){ static char out[2048]; int n = atoi(argv[1]), gap = atoi(argv[2]), first = atoi(argv[3]);
  for (int k = 0; k < lm12_nrep(); k++){ lm12_tone(lm12_rep_text(k), n, gap, first, out, sizeof out); printf("%s\n", out); } }
