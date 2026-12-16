#pragma once
/* Source-specific sessions. TCP was deliberately removed in the open edition. */
enum { NAGI_SRC_USB = 0, NAGI_SRC_HTTP = 1, NAGI_SRC_TCP = 2, NAGI_SRC_BLE = 3 };
#define NAGI_MAX_INPUT 511
int nagi_core_init(void);
int nagi_heads_ram(void);
void nagi_reset_session(int src);
int nagi_valid_input(const char *s);
int nagi_handle(const char *line, char *out, int outsz, int src);
