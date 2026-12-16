#include "nagi_core.h"
#include "net.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static char out[1400];
static void request(int src,const char *text,const char *expected){
    assert(nagi_handle(text,out,sizeof out,src));
    assert(strstr(out,expected)!=NULL);
}
int main(void){
    assert(nagi_core_init());
    assert(!wifi_on()&&!ble_on());
    request(NAGI_SRC_USB,"こんにちは","intent=greeting");
    request(NAGI_SRC_USB,"/n 10","ok n=10");
    request(NAGI_SRC_USB,"/n 11","invalid argument");
    request(NAGI_SRC_USB,"/n 5abc","invalid argument");
    request(NAGI_SRC_USB,"/bench 999","invalid argument");
    request(NAGI_SRC_USB,"/first 0","ok first=0");
    request(NAGI_SRC_USB,"/gap 2","ok gap=2");
    request(NAGI_SRC_USB,"/greedy 2","invalid argument");
    request(NAGI_SRC_USB,"/wifi 1","wifi=off");
    request(NAGI_SRC_USB,"/ble 1","ble=off");
    request(NAGI_SRC_USB,"/unknown confidential-example","unknown command");
    assert(!strstr(out,"confidential-example"));
    for(int src=NAGI_SRC_HTTP;src<=NAGI_SRC_BLE;src+=2){
        request(src,"/wifi 1","commands are USB only");
        request(src,"/ble 1","commands are USB only");
        request(src,"/bench 100","commands are USB only");
        request(src,"/net","commands are USB only");
        request(src,"/n 10","commands are USB only");
        request(src,"こんにちは","おかえり");
        assert(!strstr(out,"intent="));
        assert(!strstr(out,"あなたと話すの"));
        nagi_reset_session(src);
        request(src,"こんにちは","おかえり");
    }
    assert(!nagi_handle("hello",out,sizeof out,NAGI_SRC_TCP));
    assert(!nagi_handle("hello",out,sizeof out,-1));
    assert(!nagi_valid_input("\xc0\xaf"));
    assert(!nagi_valid_input("\xed\xa0\x80"));
    assert(!nagi_valid_input("\xf4\x90\x80\x80"));
    assert(!nagi_valid_input("x\t"));
    assert(nagi_valid_input("こんにちは"));
    request(NAGI_SRC_USB,"\x01","invalid input");
    char longline[600];memset(longline,'x',sizeof longline-1);longline[sizeof longline-1]=0;
    request(NAGI_SRC_USB,longline,"invalid input");
    request(NAGI_SRC_USB,"/reset","ok reset");
    request(NAGI_SRC_USB,"こんにちは","おかえり");
    puts("secure-core: all assertions passed");
    return 0;
}
