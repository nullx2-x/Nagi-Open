#pragma once
/* Both radios are disabled in the standard build; preview must be opt-in. */
void wifi_start_ap(void); void wifi_set(int on);
int wifi_on(void); int wifi_clients(void);
const char *wifi_ssid(void); const char *wifi_diag(void);
void ble_start(void); void ble_set(int on);
int ble_on(void); int ble_connected(void); int ble_mtu(void);
const char *ble_name(void); void ble_diag(char *out,int size);
