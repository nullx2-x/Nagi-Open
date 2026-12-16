/* Default firmware: no Wi-Fi, Bluetooth, listening socket, or TLS credential. */
#include "net.h"
#include <stdio.h>
void wifi_start_ap(void){} void wifi_set(int v){(void)v;}
int wifi_on(void){return 0;} int wifi_clients(void){return 0;}
const char *wifi_ssid(void){return "off";} const char *wifi_diag(void){return "offline build";}
void ble_start(void){} void ble_set(int v){(void)v;}
int ble_on(void){return 0;} int ble_connected(void){return 0;} int ble_mtu(void){return 0;}
const char *ble_name(void){return "off";} void ble_diag(char *o,int sz){snprintf(o,sz,"offline build");}
